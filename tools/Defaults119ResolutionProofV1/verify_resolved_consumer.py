"""Private source-only four-lane NuGet evidence verifier. No CLI, network, process
launch, restore, package execution or authorization. Only synthetic fixtures run.
A future reviewed driver must bind actual Git/dev environment and native raw inputs
before calling these checks. A pure receipt never authorizes merge/deploy.
"""
import base64, hashlib, io, json, posixpath, re, stat, zipfile
import xml.etree.ElementTree as ET

RUNTIME_ENABLED = False
BASELINE = "208eb24d302600a64560b6565fde335cca3ca831"
CANDIDATE = "dd087302090cd53dd0bf8aedb996f9577396de9c"
CONTRACTS = "fe17b8cea8ace3eef5434f8b29c9038f5c975613"
DEFAULTS = "Legacy.Maliev.ServiceDefaults"
BCL = "Microsoft.Bcl.Cryptography"
PUBLIC_SOURCE = "https://api.nuget.org/v3/index.json"
TFMS = {"net10.0", "net11.0"}
VERSIONS = {BASELINE:"10.0.16", CANDIDATE:"11.0.1"}
MAX = 64 * 1024 * 1024

def require(ok):
    if not ok:
        raise ValueError("DENIED: exact standalone package proof")
def keys(obj, expected):
    require(type(obj) is dict and set(obj) == set(expected.split()))
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def sha512(raw):
    return base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii")
def valid_sha512(value):
    try: return type(value) is str and len(base64.b64decode(value, validate=True)) == 64
    except Exception: return False
def strict_json(raw):
    def pairs(items):
        d={}
        for k,v in items:
            require(k not in d);d[k]=v
        return d
    def bad(_):raise ValueError("DENIED: JSON constant")
    require(type(raw) is bytes and 0 < len(raw) <= MAX)
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=pairs,parse_constant=bad)
def safe_path(p):
    return type(p) is str and p and not p.startswith("/") and "\\" not in p and all(s not in ("",".","..") for s in p.split("/"))
def valid_root(p):
    return type(p) is str and p.startswith("/") and safe_path(p[1:]) and p == posixpath.normpath(p)

def package_probe(raw,version):
    require(type(raw) is bytes and 0 < len(raw)<=MAX)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist(); names=[v.filename for v in entries]
        require(len(entries)<=4096 and len(names)==len(set(names)) and sum(v.file_size for v in entries)<=MAX)
        require(all(safe_path(v.filename.rstrip("/")) and not stat.S_ISLNK(v.external_attr>>16) for v in entries))
        manifests=[n for n in names if n.endswith(".nuspec")]
        require(manifests==[DEFAULTS+".nuspec"])
        manifest=z.read(manifests[0])
        require(b"<!DOCTYPE" not in manifest.upper() and b"<!ENTITY" not in manifest.upper())
        root=ET.fromstring(manifest)
        meta=root.findall("./{*}metadata");require(len(meta)==1)
        require(meta[0].findtext("./{*}id")==DEFAULTS and meta[0].findtext("./{*}version")=="1.0.0")
        groups=meta[0].findall("./{*}dependencies/{*}group")
        require(len(groups)==2 and {g.attrib.get("targetFramework") for g in groups}==TFMS)
        for group in groups:
            deps=[x.attrib for x in group.findall("./{*}dependency")]
            matches=[d for d in deps if d.get("id","").lower()==BCL.lower()]
            require(len(matches)==1 and matches[0].get("id")==BCL and matches[0].get("version")==version)
            require("lib/"+group.attrib["targetFramework"]+"/"+DEFAULTS+".dll" in names)
        return {"packageSHA256":sha(raw),"packageSHA512":sha512(raw),"nuspecSHA256":sha(manifest),"declaredBCL":version}

def package_map(target,libraries):
    require(type(target) is dict and type(libraries) is dict and set(target)==set(libraries))
    result={}
    for k, item in target.items():
        require(type(k) is str and k.count("/")==1 and type(item) is dict and item.get("type")=="package")
        ident,version=k.split("/")
        require(bool(ident) and bool(version) and ident.lower() not in result)
        lib=libraries[k]
        require(type(lib) is dict and lib.get("type")=="package" and valid_sha512(lib.get("sha512")))
        require(type(lib.get("files")) is list and len(set(lib["files"]))==len(lib["files"]) and all(safe_path(p) for p in lib["files"]))
        result[ident.lower()]=(k,version)
    return result

def selected_assets(item,lib,assembly):
    out={}
    for field in ("compile","runtime"):
        selected=item.get(field)
        require(type(selected) is dict and bool(selected))
        paths=sorted(selected)
        require(all(safe_path(p) and p in lib["files"] for p in paths))
        # Prove a real selected DLL, not a placeholder or an unrelated DLL.
        matching=[p for p in paths if posixpath.basename(p)==assembly+".dll"]
        require(len(matching)==1 and all(p.endswith(".dll") or p.endswith("/_._") for p in paths))
        out[field]=paths
    return out

def validate_installed(raw, identity, version, selected, installed):
    """Require actual selected extracted DLL bytes to match exact verified archive.
    Actual runtime must perform bounded path-owned reads, never extract arbitrary ZIP entries.
    """
    require(type(raw) is bytes and 0 < len(raw)<=MAX)
    expected={p for values in selected.values() for p in values}
    require(type(installed) is dict and set(installed)==expected)
    hashes={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist(); names=[e.filename for e in entries]
        require(len(entries)<=4096 and len(names)==len(set(names)) and sum(e.file_size for e in entries)<=MAX)
        require(all(safe_path(e.filename.rstrip("/")) and not stat.S_ISLNK(e.external_attr>>16) for e in entries))
        manifests=[n for n in names if n.endswith(".nuspec")]
        require(manifests==[identity+".nuspec"])
        manifest=z.read(manifests[0])
        require(b"<!DOCTYPE" not in manifest.upper() and b"<!ENTITY" not in manifest.upper())
        meta=ET.fromstring(manifest).findall("./{*}metadata")
        require(len(meta)==1 and meta[0].findtext("./{*}id")==identity and meta[0].findtext("./{*}version")==version)
        for path in sorted(expected):
            require(path in names and type(installed[path]) is bytes and installed[path]==z.read(path))
            require((path.endswith("/_._") or len(installed[path])>0))
            hashes[path]=sha(installed[path])
    return {"archiveSHA256":sha(raw),"archiveSHA512":sha512(raw),"selectedExtractedSHA256":hashes}

def validate_lane(policy, assets_raw, inventory_raw, audit_raw, package_raw, crypto_raw, installed, actual_logs):
    keys(policy,"sourceHead contractsHead tfm sdk projectPath producedFeed packagesRoot")
    head=policy["sourceHead"];tfm=policy["tfm"]
    require(head in VERSIONS and policy["contractsHead"]==CONTRACTS and tfm in TFMS)
    require(policy["sdk"]==("10.0.404" if tfm=="net10.0" else "11.0.100"))
    project,feed,packages=(policy[k] for k in ("projectPath","producedFeed","packagesRoot"))
    require(all(valid_root(p) for p in (project,feed,packages)) and len({project,feed,packages})==3)
    require(project.endswith("/Consumer.csproj") and not project.startswith(feed+"/") and not project.startswith(packages+"/"))
    version=VERSIONS[head]; pkg=package_probe(package_raw,version)
    assets=strict_json(assets_raw);inv=strict_json(inventory_raw);audit=strict_json(audit_raw)
    require(assets.get("version")==3 and set(assets.get("targets",{}))=={tfm})
    require(not assets.get("logs")) # any restored diagnostic requires review, no suppression
    p=assets.get("project");require(type(p) is dict and set(p.get("frameworks",{}))=={tfm})
    restore=p["restore"]
    require(restore.get("projectPath")==project and restore.get("projectStyle")=="PackageReference")
    require(restore.get("originalTargetFrameworks")==[tfm] and set(restore.get("frameworks",{}))=={tfm})
    require(restore["frameworks"][tfm].get("projectReferences")=={})
    require(set(restore.get("sources",{}))=={PUBLIC_SOURCE,feed})
    require(str(restore.get("packagesPath","")).rstrip("/")==packages and {x.rstrip("/") for x in assets.get("packageFolders",{})}=={packages})
    warnings=restore.get("warningProperties",{})
    require(warnings.get("allWarningsAsErrors") is True and not warnings.get("noWarn") and not warnings.get("warnNotAsError"))
    require(warnings.get("warnAsError")==["NU1605"])
    require(restore.get("restoreAuditProperties")=={"enableAudit":"true","auditLevel":"low","auditMode":"all"})
    deps=p["frameworks"][tfm].get("dependencies")
    require(type(deps) is dict and set(deps)=={DEFAULTS} and deps[DEFAULTS].get("target")=="Package" and deps[DEFAULTS].get("version")=="[1.0.0, 1.0.0]")
    target=assets["targets"][tfm];libs=assets["libraries"]
    resolved=package_map(target,libs)
    require(resolved.get(DEFAULTS.lower())==(DEFAULTS+"/1.0.0","1.0.0"))
    require(resolved.get(BCL.lower())==(BCL+"/"+version,version))
    require(libs[DEFAULTS+"/1.0.0"]["sha512"]==pkg["packageSHA512"])
    # The package's manifest, actual restore dependency graph and complete report must agree.
    d=target[DEFAULTS+"/1.0.0"]
    require(d.get("dependencies",{}).get(BCL)==version)
    defaults_assets=selected_assets(d,libs[DEFAULTS+"/1.0.0"],DEFAULTS)
    require(defaults_assets=={"compile":["lib/"+tfm+"/"+DEFAULTS+".dll"],"runtime":["lib/"+tfm+"/"+DEFAULTS+".dll"]})
    bcl_assets=selected_assets(target[BCL+"/"+version],libs[BCL+"/"+version],BCL)
    binding=libs[BCL+"/"+version]["sha512"]
    require(type(crypto_raw) is bytes and sha512(crypto_raw)==binding)
    keys(installed,"defaults crypto")
    defaults_extracted=validate_installed(package_raw,DEFAULTS,"1.0.0",defaults_assets,installed["defaults"])
    crypto_extracted=validate_installed(crypto_raw,BCL,version,bcl_assets,installed["crypto"])

    require(inv.get("version")==1 and inv.get("parameters")=="--include-transitive")
    require(type(inv.get("projects")) is list and len(inv["projects"])==1 and inv["projects"][0].get("path")==project)
    frames=inv["projects"][0].get("frameworks");require(type(frames) is list and len(frames)==1 and frames[0].get("framework")==tfm)
    actual={}
    for group in ("topLevelPackages","transitivePackages"):
        rows=frames[0].get(group,[]);require(type(rows) is list)
        if group=="topLevelPackages":require(len(rows)==1 and rows[0].get("id")==DEFAULTS)
        for row in rows:
            require(type(row) is dict and type(row.get("id")) is str and type(row.get("resolvedVersion")) is str)
            ident=row["id"].lower();require(ident not in actual and not row.get("vulnerabilities"))
            actual[ident]=row["resolvedVersion"]
    require(actual=={ident:v[1] for ident,v in resolved.items()})
    require(audit.get("version")==1 and audit.get("parameters")=="--vulnerable --include-transitive")
    require(audit.get("sources")==[PUBLIC_SOURCE] and type(audit.get("projects")) is list and len(audit["projects"])==1)
    a=audit["projects"][0];require(a.get("path")==project and set(a)<={"path","frameworks"})
    vulnerability_frames=a.get("frameworks",[])
    require(type(vulnerability_frames) is list)
    if vulnerability_frames:
        require(len(vulnerability_frames)==1 and vulnerability_frames[0].get("framework")==tfm)
        require(set(vulnerability_frames[0])<={"framework","topLevelPackages","transitivePackages"})
        require(all(vulnerability_frames[0].get(g,[])==[] for g in ("topLevelPackages","transitivePackages")))

    # Actual process results MUST be supplied by a later separately reviewed trusted
    # runner; fixture dictionaries are not authority. Receipts include raw hashes.
    keys(actual_logs,"restore build inventory audit")
    logs={}
    for step,row in actual_logs.items():
        keys(row,"exitCode stdout stderr")
        require(type(row["exitCode"]) is int and row["exitCode"]==0)
        require(type(row["stdout"]) is bytes and type(row["stderr"]) is bytes and len(row["stdout"])<=MAX and len(row["stderr"])<=MAX)
        if step in ("inventory","audit"):
            require(row["stdout"]==(inventory_raw if step=="inventory" else audit_raw) and row["stderr"]==b"")
        else:
            # No warning/error records and no NU1605/NU190x, including audit unavailable.
            require(row["stderr"]==b"")
            require(re.search(rb"\bNU(?:1605|190[0-4])\b|\b(?:warning|error)(?:\s+[A-Z]{2,}[0-9]+)?\s*:",row["stdout"],re.I) is None)
        if step=="build":
            require(re.search(rb"(?im)^\s*Build succeeded\.\s*$",row["stdout"]) is not None)
            require(re.search(rb"(?im)^\s*0 Warning\(s\)\s*$",row["stdout"]) is not None and re.search(rb"(?im)^\s*0 Error\(s\)\s*$",row["stdout"]) is not None)
        logs[step]={"stdoutSHA256":sha(row["stdout"]),"stderrSHA256":sha(row["stderr"]),"exitCode":0}
    return {"schema":"defaults119-resolved-consumer-review-only","sourceHead":head,"contractsHead":CONTRACTS,"sdk":policy["sdk"],"tfm":tfm,
        **pkg,"resolvedBCL":version,"bclAssets":bcl_assets,"defaultsAssets":defaults_assets,
        "bclNugetSHA512":binding,"defaultsExactSelectedBytes":defaults_extracted,"bclExactSelectedBytes":crypto_extracted,"packageCount":len(resolved),
        "assetsSHA256":sha(assets_raw),"inventorySHA256":sha(inventory_raw),"vulnerabilitySHA256":sha(audit_raw),
        "actualProcessReceipt":logs,"vulnerabilities":0,"runtimeAuthorized":False,"admission":False,"deployment":False}

def validate_matrix(lanes):
    require(type(lanes) is list and len(lanes)==4)
    receipts=[validate_lane(*args) for args in lanes]
    require({(x["sourceHead"],x["tfm"]) for x in receipts}=={(h,t) for h in VERSIONS for t in TFMS})
    hashes={}
    for h in VERSIONS:
        rows=[x for x in receipts if x["sourceHead"]==h]
        require(len({x["packageSHA512"] for x in rows})==1 and len({x["packageSHA256"] for x in rows})==1)
        require(len({x["bclNugetSHA512"] for x in rows})==1 and len({x["bclExactSelectedBytes"]["archiveSHA256"] for x in rows})==1)
        hashes[h]=rows[0]["packageSHA256"]
    require(len(set(hashes.values()))==2)
    return {"schema":"defaults119-standalone-actual-resolution-proposal","receipts":receipts,
            "runtimeAuthorized":False,"admission":False,"deployment":False}

def execute(*_args,**_kwargs):
    raise RuntimeError("DENIED: private source-only proposal")
