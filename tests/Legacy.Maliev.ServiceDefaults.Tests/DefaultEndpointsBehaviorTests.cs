using System.Diagnostics.Metrics;
using System.Globalization;
using System.Net;
using System.Text.Json;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Diagnostics.HealthChecks;
using Microsoft.Extensions.Hosting;

namespace Legacy.Maliev.ServiceDefaults.Tests;

public sealed class DefaultEndpointsBehaviorTests
{
    [Fact]
    public void MapDefaultEndpoints_RejectsMissingServicePrefix()
    {
        var builder = WebApplication.CreateBuilder();
        using var app = builder.Build();

        Assert.Throws<ArgumentException>(() => app.MapDefaultEndpoints(" "));
    }

    [Fact]
    public async Task DefaultEndpoints_ExposeAnonymousHealthAndSanitizedReadiness()
    {
        var builder = WebApplication.CreateBuilder(new WebApplicationOptions
        {
            EnvironmentName = Environments.Development,
            ApplicationName = typeof(DefaultEndpointsBehaviorTests).Assembly.GetName().Name
        });
        builder.Configuration["OTEL_EXPORTER_OTLP_ENDPOINT"] = null;
        builder.Configuration["Observability:TracingEnabled"] = "true";
        builder.Configuration["Observability:RuntimeMetricsEnabled"] = "false";
        builder.WebHost.UseTestServer();
        builder.AddServiceDefaults();
        builder.Services.AddHealthChecks().AddCheck(
            "controlled-dependency",
            () => HealthCheckResult.Unhealthy("private infrastructure detail"));

        await using var app = builder.Build();
        app.MapDefaultEndpoints("review");
        await app.StartAsync();
        using var client = app.GetTestClient();

        Assert.Equal("Healthy", await client.GetStringAsync("/review/aspire-liveness"));
        Assert.Equal("Healthy", await client.GetStringAsync("/review/liveness"));

        using var readiness = await client.GetAsync("/review/readiness");
        Assert.Equal(HttpStatusCode.ServiceUnavailable, readiness.StatusCode);
        Assert.Equal("application/json", readiness.Content.Headers.ContentType?.MediaType);
        var body = await readiness.Content.ReadAsStringAsync();
        Assert.DoesNotContain("private infrastructure detail", body, StringComparison.Ordinal);
        using var document = JsonDocument.Parse(body);
        Assert.Equal("Unhealthy", document.RootElement.GetProperty("status").GetString());
        var check = document.RootElement.GetProperty("checks").GetProperty("controlled-dependency");
        Assert.Equal("Unhealthy", check.GetProperty("status").GetString());
        Assert.True(check.GetProperty("duration").GetDouble() >= 0);
        Assert.True(document.RootElement.GetProperty("totalDuration").GetDouble() >= 0);

        using var metrics = await client.GetAsync("/review/metrics");
        Assert.Equal(HttpStatusCode.OK, metrics.StatusCode);
    }

    [Fact]
    public async Task DefaultEndpoints_ScrapeServiceCounterGaugeAndHistogramValues()
    {
        var builder = WebApplication.CreateBuilder(new WebApplicationOptions
        {
            EnvironmentName = Environments.Development,
            ApplicationName = typeof(DefaultEndpointsBehaviorTests).Assembly.GetName().Name
        });
        builder.Configuration["OTEL_EXPORTER_OTLP_ENDPOINT"] = null;
        builder.Configuration["Observability:TracingEnabled"] = "false";
        builder.Configuration["Observability:RuntimeMetricsEnabled"] = "false";
        builder.WebHost.UseTestServer();

        var prefix = $"review_{Guid.NewGuid():N}";
        using var meter = new Meter(prefix, "1.0.0");
        builder.AddServiceDefaults();
        builder.AddServiceMeters(meter.Name);
        await using var app = builder.Build();
        app.MapDefaultEndpoints("review");
        await app.StartAsync();

        meter.CreateCounter<long>($"{prefix}_operations").Add(7);
        meter.CreateGauge<double>($"{prefix}_fraction").Record(2.75);
        meter.CreateHistogram<double>($"{prefix}_duration").Record(0.375);

        using var client = app.GetTestClient();
        client.DefaultRequestHeaders.Accept.ParseAdd("text/plain; version=0.0.4");
        using var response = await client.GetAsync("/review/metrics");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        var lines = body.Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        Assert.NotEmpty(lines);
        AssertSample($"{prefix}_operations_total", 7);
        AssertSample($"{prefix}_fraction", 2.75);
        AssertSample($"{prefix}_duration_count", 1);
        AssertSample($"{prefix}_duration_sum", 0.375);

        void AssertSample(string name, double expected)
        {
            var line = Assert.Single(lines, row => row.StartsWith(name + " ", StringComparison.Ordinal)
                || row.StartsWith(name + "{", StringComparison.Ordinal));
            // Scope labels can include the meter version. A timestamp may follow the sample.
            var start = line[name.Length] == '{' ? line.IndexOf('}', name.Length) + 1 : name.Length;
            var value = line[start..].TrimStart().Split(' ', 2)[0];
            Assert.Equal(expected, double.Parse(value, CultureInfo.InvariantCulture));
        }
    }
}
