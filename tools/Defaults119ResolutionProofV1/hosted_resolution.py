"""Standalone public-source, no-deploy synthetic package proof on GitHub-hosted CI.
This command can run only on the exact new opened-Draft, same-repository event.
No admission, production, test, service process, database, or package publication.
"""
import datetime,hashlib,json,os,pathlib,re,secrets,selectors,signal,subprocess,sys,time,urllib.request
import standalone_driver as driver
import verify_resolved_consumer as proof
REPO="MALIEV-Co-Ltd/Legacy.Maliev.ServiceDefaults"
REPO_ID=1304097038
OWNER=18647332
BASE_REF="codex/defaults119-resolution-proof-base-v4"
HEAD_REF="codex/defaults119-resolution-proof-head-v4"
WORKFLOW=".github/workflows/defaults119-resolution-proof-v4.yml"
ADDITIONS={WORKFLOW,*{"tools/Defaults119ResolutionProofV1/"+f for f in ("hosted_resolution.py","standalone_driver.py","verify_resolved_consumer.py")}}
TREES={
 proof.BASELINE:("71f964ef3b78b1840a1a90ce1636115156cfed23","9c143693f85514c96fd74882f24e30ae64387b9e4576d399ded2c63c2816de17"),
 proof.CANDIDATE:("76273a9edd78163134aafba898af48d8545a971c","b682fed418947c570152ec0d0151f1232491d69f1d6ec9ce5e50542d0946edcd"),
 proof.CONTRACTS:("2d3bcdc7f093fac096128dfb00193aa145776c5b","911e19a9154574476ac322040065f04a8e57d4ec6654a4906ead5d0503283d39")}
MAX=64*1024*1024
REASONS=frozenset({
 "INVARIANT_DENIED","RUNNER_CONTEXT","EVENT_SCHEMA","EVENT_OPEN_DRAFT","EVENT_SENDER",
 "EVENT_REPO","EVENT_REFS","EVENT_HEAD_SHA","EVENT_MERGE_NULL","EVENT_MERGE_MALFORMED",
 "EVENT_PR_NUMBER","ENV_REPOSITORY","ENV_ACTOR_ATTEMPT","ENV_MERGE_REF",
 "ENV_WORKFLOW","ENV_RUN_ID","CONTROL_HEAD","CONTROL_HEAD_READBACK","CONTROL_HEAD_OBJECT","CONTROL_MERGE_OBJECT","CONTROL_COMMIT_PARENT_TREE",
 "SOURCE_CHECKOUT_HEAD","SOURCE_CHECKOUT_READBACK","SOURCE_BASELINE_OBJECT","SOURCE_CANDIDATE_OBJECT","SOURCE_CONTRACTS_OBJECT","SOURCE_TREE_PIN","SOURCE_DELTA",
 "CONTROL_ADDITIONS","CONTROL_FILE_BYTES","UNEXPECTED_FAILURE",
 "API_HTTP_DENIED","API_RESPONSE_DENIED","API_PR_BINDING","API_RUN_BINDING","API_ATTEMPT_BINDING",
 "API_WORKFLOW_BINDING","API_PR_DRIFT","API_SCHEMA_DENIED","API_FRESHNESS",
 "QUALIFY_ROOT_SCOPE","QUALIFY_PREFLIGHT_READ","QUALIFY_PREFLIGHT_BINDING","QUALIFY_DOTNET_PATH",
 "SDK_LIST_READ","RUNTIME_LIST_READ","SDK_LIST_SET","RUNTIME_LIST_SET","SDK_LIST_PATH","RUNTIME_LIST_PATH","QUALIFY_COMMAND_PLAN",
})
class Denied(ValueError):
    def __init__(self,reason):
        super().__init__("DENIED")
        self.reason=reason if reason in REASONS else "UNEXPECTED_FAILURE"
def need(x,reason="INVARIANT_DENIED"):
    if not x:raise Denied(reason)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def exclusive(p,raw):
    need(type(raw) is bytes and len(raw)<=MAX)
    p.parent.mkdir(parents=True,exist_ok=True)
    for q in (p.parent,*p.parent.parents):need(not q.is_symlink())
    with p.open("xb") as f:f.write(raw)
def read(p,root):return driver.owned_path_read(str(p),str(root),"file")
def event_identity(event,env):
    try:
        p=event["pull_request"];sender=event["sender"]
        need(event["action"]=="opened" and p["draft"] is True and event["repository"]["id"]==REPO_ID,"EVENT_OPEN_DRAFT")
        need(sender["id"]==OWNER and sender["login"]=="natthapolvanasrivilai" and sender["type"]=="User","EVENT_SENDER")
        need(p["head"]["repo"]["id"]==p["base"]["repo"]["id"]==REPO_ID,"EVENT_REPO")
        need(p["head"]["ref"]==HEAD_REF and p["base"]["ref"]==BASE_REF and p["base"]["sha"]==proof.BASELINE,"EVENT_REFS")
        need(driver.hex40(p["head"]["sha"]),"EVENT_HEAD_SHA")
        original_merge=p["merge_commit_sha"] # missing field remains denied
        need(original_merge is None or driver.hex40(original_merge),"EVENT_MERGE_MALFORMED")
        need(type(event["number"]) is int and event["number"]>0 and event["number"]==p["number"],"EVENT_PR_NUMBER")
        need(type(p["id"]) is int and p["id"]>0,"EVENT_PR_NUMBER")
        need(env["GITHUB_REPOSITORY"]==REPO and env["GITHUB_REPOSITORY_ID"]==str(REPO_ID),"ENV_REPOSITORY")
        need(env["GITHUB_EVENT_NAME"]=="pull_request" and env["GITHUB_RUN_ATTEMPT"]=="1" and env["GITHUB_ACTOR_ID"]==str(OWNER),"ENV_ACTOR_ATTEMPT")
        need(driver.hex40(env["GITHUB_SHA"]) and (original_merge is None or env["GITHUB_SHA"]==original_merge) and env["GITHUB_REF"]=="refs/pull/"+str(p["number"])+"/merge","ENV_MERGE_REF")
        need(env["GITHUB_WORKFLOW_REF"]==REPO+"/"+WORKFLOW+"@"+env["GITHUB_REF"],"ENV_WORKFLOW")
        need(re.fullmatch("[1-9][0-9]*",env["GITHUB_RUN_ID"]) is not None,"ENV_RUN_ID")
        timestamp(p["created_at"])
        return {"runId":env["GITHUB_RUN_ID"],"attempt":1,"pr":p["number"],"prId":p["id"],"createdAt":p["created_at"],
                "base":p["base"]["sha"],"head":p["head"]["sha"],"merge":env["GITHUB_SHA"],"originalEventMergeNull":original_merge is None}
    except (KeyError,TypeError):raise Denied("EVENT_SCHEMA") from None

# These functions do not grant any authority on caller-provided metadata. The
# only runtime caller obtains observations via fixed same-repo public HTTPS GET.
# Non-null mismatch/missing is rejected above; a present-null original merge
# remains a recorded fact, never replaced in the raw event.
PUBLIC_API="https://api.github.com/repos/"+REPO
API_MAX=2*1024*1024
def positive(v):return type(v) is int and v>0
def timestamp(v):
    need(type(v) is str and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",v) is not None,"API_FRESHNESS")
    try:return datetime.datetime.fromisoformat(v.replace("Z","+00:00"))
    except ValueError:raise Denied("API_FRESHNESS") from None
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise Denied("API_HTTP_DENIED")
def api_url(kind,ident):
    need(positive(ident),"API_RESPONSE_DENIED")
    suffix={"pr":"pulls/"+str(ident),"run":"actions/runs/"+str(ident),
            "attempt":"actions/runs/"+str(ident)+"/attempts/1","workflow":"actions/workflows/"+str(ident)}
    need(kind in suffix,"API_RESPONSE_DENIED")
    return PUBLIC_API+"/"+suffix[kind]
def public_get(kind,ident):
    url=api_url(kind,ident)
    req=urllib.request.Request(url,method="GET",headers={"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","User-Agent":"Standalone-public-package-evidence","Cache-Control":"no-cache"})
    # Linux hosted main-thread bounded absolute deadline plus socket timeout.
    old_handler=signal.getsignal(signal.SIGALRM)
    need(signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),"API_HTTP_DENIED")
    def expired(_signum,_frame):raise Denied("API_HTTP_DENIED")
    signal.signal(signal.SIGALRM,expired)
    signal.setitimer(signal.ITIMER_REAL,15.0)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as response:
            need(response.status==200 and response.geturl()==url,"API_HTTP_DENIED")
            need(response.headers.get_content_type() in ("application/json","application/vnd.github+json"),"API_RESPONSE_DENIED")
            length=response.headers.get("Content-Length")
            if length is not None:need(length.isdigit() and 0<int(length)<=API_MAX,"API_RESPONSE_DENIED")
            raw=response.read(API_MAX+1)
            need(0<len(raw)<=API_MAX,"API_RESPONSE_DENIED")
            return proof.strict_json(raw),digest(raw)
    except Denied:raise
    except Exception:raise Denied("API_HTTP_DENIED") from None
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,old_handler)
def public_owner(obj):
    return type(obj) is dict and obj.get("id")==OWNER and obj.get("login")=="natthapolvanasrivilai" and obj.get("type")=="User"
def api_side(side,ref,sha):
    return side["repo"]["id"]==REPO_ID and side["ref"]==ref and side["sha"]==sha
def pr_binding(pr,auth):
    try:
        need(pr["id"]==auth["prId"] and pr["number"]==auth["pr"] and pr["state"]=="open" and pr["draft"] is True and pr["merged"] is False,"API_PR_BINDING")
        need(public_owner(pr["user"]) and api_side(pr["head"],HEAD_REF,auth["head"]) and api_side(pr["base"],BASE_REF,auth["base"]),"API_PR_BINDING")
        need(pr["merge_commit_sha"]==auth["merge"] and driver.hex40(pr["merge_commit_sha"]),"API_PR_BINDING")
        need(pr["created_at"]==auth["createdAt"],"API_PR_BINDING")
        need(timestamp(pr["updated_at"])>=timestamp(pr["created_at"]),"API_FRESHNESS")
        return {"id":pr["id"],"number":pr["number"],"createdAt":pr["created_at"],"updatedAt":pr["updated_at"],
                "draft":True,"head":auth["head"],"base":auth["base"],"merge":auth["merge"]}
    except (KeyError,TypeError):raise Denied("API_SCHEMA_DENIED") from None
def run_binding(run,auth,reason):
    try:
        need(run["id"]==int(auth["runId"]) and run["run_attempt"]==1 and positive(run["workflow_id"]),reason)
        need(run["event"]=="pull_request" and run["status"]=="in_progress" and run["conclusion"] is None,reason)
        need(run["path"]==WORKFLOW and run["head_sha"]==auth["head"] and run["head_branch"]==HEAD_REF,reason)
        need(run["repository"]["id"]==REPO_ID and run["head_repository"]["id"]==REPO_ID,reason)
        need(public_owner(run["actor"]) and public_owner(run["triggering_actor"]),reason)
        delta=timestamp(run["created_at"])-timestamp(auth["createdAt"])
        need(datetime.timedelta(0)<=delta<=datetime.timedelta(minutes=10),"API_FRESHNESS")
        prs=run["pull_requests"];need(type(prs) is list,reason)
        exact=[x for x in prs if x.get("number")==auth["pr"] or x.get("id")==auth["prId"]]
        need(len(exact)==1 and exact[0]["id"]==auth["prId"] and exact[0]["number"]==auth["pr"],reason)
        need(api_side(exact[0]["head"],HEAD_REF,auth["head"]) and api_side(exact[0]["base"],BASE_REF,auth["base"]),reason)
        need(not any(x.get("number")!=auth["pr"] and x.get("base",{}).get("ref")==BASE_REF for x in prs),reason)
        return {"id":run["id"],"attempt":1,"workflowId":run["workflow_id"],"createdAt":run["created_at"],
                "head":auth["head"],"base":auth["base"],"pr":auth["pr"],"prId":auth["prId"]}
    except (KeyError,TypeError):raise Denied("API_SCHEMA_DENIED") from None
def authority_reads(auth,fetch=public_get):
    # fetch injection is solely for pure fixture tests; runtime always uses the
    # fixed public_get, never a network URL or authority from a caller.
    first,h1=fetch("pr",auth["pr"]);run,h2=fetch("run",int(auth["runId"]));attempt,h3=fetch("attempt",int(auth["runId"]))
    pr=pr_binding(first,auth);rb=run_binding(run,auth,"API_RUN_BINDING")
    need(run_binding(attempt,auth,"API_ATTEMPT_BINDING")==rb,"API_ATTEMPT_BINDING")
    wf,h4=fetch("workflow",rb["workflowId"])
    try:need(wf["id"]==rb["workflowId"] and wf["path"]==WORKFLOW and wf["state"]=="active","API_WORKFLOW_BINDING")
    except (KeyError,TypeError):raise Denied("API_SCHEMA_DENIED") from None
    need(all(driver.hex64(x) for x in (h1,h2,h3,h4)),"API_RESPONSE_DENIED")
    second,h5=fetch("pr",auth["pr"])
    need(pr_binding(second,auth)==pr,"API_PR_DRIFT")
    need(driver.hex64(h5),"API_RESPONSE_DENIED")
    return {"identity":{"pr":pr,"run":rb,"workflowPath":WORKFLOW,"originalEventMergeNull":auth["originalEventMergeNull"]},
            "responseHashes":[h1,h2,h3,h4,h5]}
def authority_recheck(auth,authority,fetch=public_get):
    pr,h1=fetch("pr",auth["pr"]);attempt,h2=fetch("attempt",int(auth["runId"]))
    need(pr_binding(pr,auth)==authority["identity"]["pr"],"API_PR_DRIFT")
    need(run_binding(attempt,auth,"API_ATTEMPT_BINDING")==authority["identity"]["run"],"API_ATTEMPT_BINDING")
    need(driver.hex64(h1) and driver.hex64(h2),"API_RESPONSE_DENIED")
    return [h1,h2]
def public_event(event,env):
    # Existing event-only helper deliberately cannot authorize a null merge.
    auth=event_identity(event,env)
    need(not auth["originalEventMergeNull"],"EVENT_MERGE_NULL")
    return auth

def git(repo,*args):
    env={"PATH":"/usr/bin:/bin","HOME":"/nonexistent","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0","GIT_NO_REPLACE_OBJECTS":"1"}
    raw=subprocess.check_output(["/usr/bin/git","-C",str(repo),*args],env=env,timeout=30,stderr=subprocess.DEVNULL)
    need(len(raw)<=MAX);return raw
def object_snapshot(repo,commit):
    raw=git(repo,"cat-file","commit",commit);need(driver.git_object_hash("commit",raw)==commit)
    entries={};blobs={}
    for entry in git(repo,"ls-tree","-rz",commit).split(b"\0"):
        if not entry:continue
        meta,path=entry.split(b"\t",1);mode,kind,oid=meta.decode().split()
        path=path.decode("utf-8");need(kind=="blob" and path not in entries and driver.safe_relative(path))
        entries[path]={"mode":mode,"blob":oid};blob=git(repo,"cat-file","blob",oid)
        need(driver.git_object_hash("blob",blob)==oid);blobs[path]=blob
    tree=driver.reconstruct_tree(entries)
    header=raw.split(b"\n\n",1)[0].splitlines()
    need([x[5:].decode() for x in header if x.startswith(b"tree ")]==[tree])
    parents=[x[7:].decode() for x in header if x.startswith(b"parent ")]
    return raw,tree,parents,entries,blobs
def validate_sources(workspace,auth):
    control=workspace/"control"
    try:actual_control_head=git(control,"rev-parse","HEAD").decode().strip()
    except Exception:raise Denied("CONTROL_HEAD_READBACK") from None
    need(actual_control_head==auth["merge"],"CONTROL_HEAD")
    try:_,ct,cp,ce,cb=object_snapshot(control,auth["head"])
    except Exception:raise Denied("CONTROL_HEAD_OBJECT") from None
    try:_,mt,mp,me,_=object_snapshot(control,auth["merge"])
    except Exception:raise Denied("CONTROL_MERGE_OBJECT") from None
    need(cp==[proof.BASELINE] and mp==[proof.BASELINE,auth["head"]] and mt==ct and me==ce,"CONTROL_COMMIT_PARENT_TREE")
    data={}
    for label,commit,proj in (("baseline",proof.BASELINE,driver.DEFAULTS_PROJECT),("candidate",proof.CANDIDATE,driver.DEFAULTS_PROJECT),("contracts",proof.CONTRACTS,driver.CONTRACTS_PROJECT)):
        repo=workspace/label
        try:actual_source_head=git(repo,"rev-parse","HEAD").decode().strip()
        except Exception:raise Denied("SOURCE_CHECKOUT_READBACK") from None
        need(actual_source_head==commit,"SOURCE_CHECKOUT_HEAD")
        try:
            raw,tree,parents,entries,blobs=object_snapshot(repo,commit)
            res=driver.verify_git_snapshot(commit,raw,entries,blobs,tree,proj)
        except Exception:raise Denied({"baseline":"SOURCE_BASELINE_OBJECT","candidate":"SOURCE_CANDIDATE_OBJECT","contracts":"SOURCE_CONTRACTS_OBJECT"}[label]) from None
        need((tree,res["trackedTreeSHA256"])==TREES[commit],"SOURCE_TREE_PIN")
        data[label]=(res,entries,blobs,parents)
    a,b=data["baseline"],data["candidate"]
    try:driver.verify_exact_delta(a[1],b[1],a[2][driver.DEFAULTS_PROJECT],b[2][driver.DEFAULTS_PROJECT],b[3])
    except Exception:raise Denied("SOURCE_DELTA") from None
    need(set(ce)-set(a[1])==ADDITIONS and set(a[1])<=set(ce),"CONTROL_ADDITIONS")
    need(all(ce[p]==entry for p,entry in a[1].items()),"CONTROL_ADDITIONS")
    for p in ADDITIONS:
        try:matched=ce[p]["mode"]=="100644" and read(control/p,control)==cb[p]
        except Exception:raise Denied("CONTROL_FILE_BYTES") from None
        need(matched,"CONTROL_FILE_BYTES")
    return data
def current():
    env=os.environ
    need(env.get("GITHUB_ACTIONS")=="true" and env.get("RUNNER_ENVIRONMENT")=="github-hosted","RUNNER_CONTEXT")
    workspace=pathlib.Path(env["GITHUB_WORKSPACE"]);temp=pathlib.Path(env["RUNNER_TEMP"])
    event=proof.strict_json(pathlib.Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    auth=event_identity(event,env)
    authority=authority_reads(auth)
    return workspace,temp,auth,authority
def preflight():
    w,t,auth,authority=current();data=validate_sources(w,auth)
    # Exact stable same PR/run must remain after actual Git object verification.
    stable_hashes=authority_recheck(auth,authority)
    root=t/("defaults119-standalone-"+secrets.token_hex(12))
    driver.root_scope(str(t),str(root));root.mkdir(mode=0o700)
    (root/"evidence").mkdir(mode=0o700)
    record={"schema":"defaults119-hosted-preflight-v1","actualRun":auth,"runRoot":str(root),"sourceObjects":[x[0] for x in data.values()],
            "authorityIdentity":authority["identity"],"publicReadHashes":authority["responseHashes"]+stable_hashes,
            "noProduction":True,"noDeployment":True,"noFinancialTestsOrDB":True,
            "domainRestrictedEgressClaimed":False,"qualificationOnly":True}
    exclusive(root/"evidence"/"preflight.json",json.dumps(record,sort_keys=True,indent=2).encode()+b"\n")
    with open(os.environ["GITHUB_ENV"],"a",encoding="utf-8") as f:
        f.write("DEFAULTS119_ROOT="+str(root)+"\nDOTNET_INSTALL_DIR="+str(root/"toolchain")+"\n")
    print("PREFLIGHT_EXACT_PUBLIC_SOURCE_ONLY")
def validate_preflight_record(record,auth,root,temp,sources,authority):
    driver.root_scope(str(temp),str(root))
    hashes=record.get("publicReadHashes")
    need(type(hashes) is list and len(hashes)==7 and all(driver.hex64(x) for x in hashes),"API_RESPONSE_DENIED")
    need(record=={"schema":"defaults119-hosted-preflight-v1","actualRun":auth,"runRoot":str(root),
                  "authorityIdentity":authority["identity"],"publicReadHashes":hashes,
                  "sourceObjects":sources,"noProduction":True,"noDeployment":True,"noFinancialTestsOrDB":True,
                  "domainRestrictedEgressClaimed":False,"qualificationOnly":True})
    need(auth["base"]==proof.BASELINE and driver.hex40(auth["head"]) and driver.hex40(auth["merge"]))
    return True
def materialize(root,files,entries):
    need(not root.exists());root.mkdir(parents=True,mode=0o700)
    for path,raw in files.items():
        need(driver.safe_relative(path));dest=root/path
        exclusive(dest,raw);dest.chmod(0o700 if entries[path]["mode"]=="100755" else 0o600)
def run_step(step,canonical_index,workspace,root,dot):
    driver.verify_step_against_plan(step,str(workspace),str(root),str(dot),canonical_index)
    cwd=pathlib.Path(step.cwd);need(cwd.is_dir() and not cwd.is_symlink())
    for key in ("HOME","DOTNET_CLI_HOME","NUGET_PACKAGES","NUGET_HTTP_CACHE_PATH","TMPDIR"):
        pathlib.Path(step.env[key]).mkdir(parents=True,exist_ok=True)
    out=pathlib.Path(step.log_prefix+".stdout");err=pathlib.Path(step.log_prefix+".stderr")
    out.parent.mkdir(parents=True,exist_ok=True)
    deadline=time.monotonic()+300
    with out.open("xb") as of,err.open("xb") as ef:
        proc=subprocess.Popen(step.argv,cwd=step.cwd,env=step.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        sel=selectors.DefaultSelector();sel.register(proc.stdout,selectors.EVENT_READ,(of,0));sel.register(proc.stderr,selectors.EVENT_READ,(ef,0))
        try:
            while sel.get_map():
                need(time.monotonic()<deadline)
                for key,_ in sel.select(timeout=0.5):
                    stream,n=key.data;chunk=os.read(key.fd,65536)
                    if not chunk:sel.unregister(key.fileobj);continue
                    need(n+len(chunk)<=MAX);stream.write(chunk);sel.modify(key.fileobj,selectors.EVENT_READ,(stream,n+len(chunk)))
            rc=proc.wait(timeout=max(0.01,deadline-time.monotonic()))
        finally:
            sel.close()
            if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
            proc.stdout.close();proc.stderr.close()
    result={"exitCode":rc,"stdout":read(out,root),"stderr":read(err,root)}
    need(rc==0)
    if step.name.endswith("-sdk") or step.name=="sdk":
        expected="11.0.100" if step.name.endswith("-sdk") else driver.SDK_PINS[cwd.name]
        need(result["stdout"].decode().strip()==expected and not result["stderr"])
    elif step.name.endswith(("-restore","-build","-pack")) or step.name in ("restore","build"):
        need(not result["stderr"] and re.search(rb"\bNU(?:1605|190[0-4])\b|\b(?:warning|error)(?:\s+[A-Z]{2,}[0-9]+)?\s*:",result["stdout"],re.I) is None)
    return result
def selected_installed(assets,cache,tfm,version):
    target=assets["targets"][tfm];result={}
    for key,ident,ver in (("defaults",proof.DEFAULTS,"1.0.0"),("crypto",proof.BCL,version)):
        item=target[ident+"/"+ver]
        paths={p for f in ("compile","runtime") for p in item[f]}
        result[key]={p:read(cache/ident.lower()/ver/p,cache) for p in paths}
    return result
def read_toolchain_list(dot,root,toolenv,flag,reason):
    try:return subprocess.check_output([str(dot),flag],env=toolenv,cwd=root,timeout=30).decode().splitlines()
    except Exception:raise Denied(reason) from None
def validate_toolchain_lists(sdks,runtimes,dot):
    # The predicates are identical to V3. Only fixed reason identifiers differ.
    need({x.split(" [")[0] for x in sdks}=={"10.0.404","11.0.100"} and len(sdks)==2,"SDK_LIST_SET")
    need({x.split(" [")[0] for x in runtimes}=={n+" "+v for n in ("Microsoft.NETCore.App","Microsoft.AspNetCore.App") for v in ("10.0.15","11.0.0")},"RUNTIME_LIST_SET")
    need(all(x.endswith("["+str(dot.parent/"sdk")+"]") for x in sdks),"SDK_LIST_PATH")
    need(all(str(dot.parent/"shared") in x for x in runtimes),"RUNTIME_LIST_PATH")
def qualify():
    w,t,auth,authority=current();data=validate_sources(w,auth)
    try:root=pathlib.Path(os.environ["DEFAULTS119_ROOT"]);driver.root_scope(str(t),str(root))
    except Exception:raise Denied("QUALIFY_ROOT_SCOPE") from None
    stable_hashes=authority_recheck(auth,authority)
    try:preflight_record=proof.strict_json(read(root/"evidence"/"preflight.json",root))
    except Exception:raise Denied("QUALIFY_PREFLIGHT_READ") from None
    try:validate_preflight_record(preflight_record,auth,root,t,[x[0] for x in data.values()],authority)
    except Denied as err:
        if err.reason!="INVARIANT_DENIED":raise
        raise Denied("QUALIFY_PREFLIGHT_BINDING") from None
    except Exception:raise Denied("QUALIFY_PREFLIGHT_BINDING") from None
    dot=root/"toolchain"/"dotnet";need(dot.is_file() and not dot.is_symlink(),"QUALIFY_DOTNET_PATH")
    # Ephemeral hosted isolation is not a network domain sandbox. No credentials
    # or production endpoints are furnished to these strictly bounded commands.
    toolenv={"PATH":"/usr/bin:/bin","HOME":str(root),"DOTNET_ROOT":str(dot.parent),"DOTNET_CLI_TELEMETRY_OPTOUT":"1","DOTNET_NOLOGO":"1"}
    sdks=read_toolchain_list(dot,root,toolenv,"--list-sdks","SDK_LIST_READ")
    runtimes=read_toolchain_list(dot,root,toolenv,"--list-runtimes","RUNTIME_LIST_READ")
    validate_toolchain_lists(sdks,runtimes,dot)
    try:steps,generated,lanes=driver.plan_commands(str(t),str(root),str(dot))
    except Exception:raise Denied("QUALIFY_COMMAND_PLAN") from None
    for label in ("baseline","candidate"):
        base=root/"pack"/label/"source"
        materialize(base/"Legacy.Maliev.ServiceDefaults",data[label][2],data[label][1])
        materialize(base/"Legacy.Maliev.CompatibilityContracts",data["contracts"][2],data["contracts"][1])
    for path,raw in generated.items():exclusive(pathlib.Path(path),raw)
    results={};feeds=set()
    for i,step in enumerate(steps):
        cwd=pathlib.Path(step.cwd)
        if cwd in {pathlib.Path(p["projectPath"]).parent for p in lanes} and cwd not in feeds:
            label=cwd.parent.name;source=root/"pack"/label/"produced"
            names={proof.DEFAULTS+".1.0.0.nupkg","Legacy.Maliev.CompatibilityContracts.1.0.0.nupkg"}
            need({p.name for p in source.iterdir()}==names)
            for n in sorted(names):exclusive(cwd/"produced"/n,read(source/n,source))
            feeds.add(cwd)
        results[(step.cwd,step.name)]=run_step(step,i,t,root,dot)
    matrix=[];pending_public_evidence=[]
    for lane in lanes:
        cwd=pathlib.Path(lane["projectPath"]).parent;cache=pathlib.Path(lane["packagesRoot"]);version=proof.VERSIONS[lane["sourceHead"]]
        assets_raw=read(cwd/"obj/project.assets.json",cwd);assets=proof.strict_json(assets_raw)
        logs={name:results[(str(cwd),name)] for name in ("restore","build","inventory","audit")}
        pkg=read(cwd/"produced"/(proof.DEFAULTS+".1.0.0.nupkg"),cwd)
        crypto=read(cache/proof.BCL.lower()/version/(proof.BCL.lower()+"."+version+".nupkg"),cache)
        installed=selected_installed(assets,cache,lane["tfm"],version)
        # First independently validate raw bytes; only public synthetic proof JSON
        # gets retained. Package archives and arbitrary process stdout not uploaded.
        args=(lane,assets_raw,logs["inventory"]["stdout"],logs["audit"]["stdout"],pkg,crypto,installed,logs)
        proof.validate_lane(*args);matrix.append(args)
        target=root/"evidence"/cwd.parent.name/cwd.name
        for name,raw in (("project.assets.json",assets_raw),("inventory.json",logs["inventory"]["stdout"]),("vulnerabilities.json",logs["audit"]["stdout"])):
            pending_public_evidence.append((target/name,raw))
    receipt=proof.validate_matrix(matrix)
    # A drift after compile cannot grant final artifact acceptance.
    artifact_hashes=authority_recheck(auth,authority)
    receipt.update(actualHostedRun=auth,publicMergeAuthority=authority["identity"],
                   publicAuthorityReadHashes=authority["responseHashes"]+stable_hashes+artifact_hashes,domainRestrictedEgressClaimed=False,noFinancialTestsOrDB=True,
                   actualToolchain={"sdks":sdks,"runtimes":runtimes,"dotnetSHA256":digest(read(dot,dot.parent))},
                   packProcessHashes=[{"source":pathlib.Path(cwd).parts[-3],"step":name,"exitCode":r["exitCode"],"stdoutSHA256":digest(r["stdout"]),"stderrSHA256":digest(r["stderr"])}
                                      for (cwd,name),r in results.items() if name.startswith(("contracts-","defaults-"))],
                   noAppOrRuntimeExecuted=True,noPublish=True,standaloneEvidenceOnly=True)
    for target,raw in pending_public_evidence:exclusive(target,raw)
    exclusive(root/"evidence"/"resolved-receipt.json",json.dumps(receipt,sort_keys=True,indent=2).encode()+b"\n")
    print("STANDALONE_PACKAGE_RESOLUTION_EVIDENCE")
if __name__=="__main__":
    try:
        need(sys.argv[1:] in (["preflight"],["qualify"]))
        (preflight if sys.argv[1]=="preflight" else qualify)()
    except Denied as err:
        print("DENIED_PACKAGE_RESOLUTION_EVIDENCE:"+err.reason,file=sys.stderr)
        raise SystemExit(1)
    except Exception:
        print("DENIED_PACKAGE_RESOLUTION_EVIDENCE:UNEXPECTED_FAILURE",file=sys.stderr)
        raise SystemExit(1)
