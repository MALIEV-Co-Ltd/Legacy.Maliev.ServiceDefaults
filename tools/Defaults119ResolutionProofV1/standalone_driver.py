"""Private exact standalone #119 driver draft, deliberately hard disabled.
No command line, no network, no source retrieval, no real restore/build or workflow.
Only immutable plans and pure fixture checks (plus read-only local preflight helpers).
Future activation needs independently reviewed sandbox, SDK and source receipts.
"""
from dataclasses import dataclass
import hashlib,json,os,re,stat,xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
import verify_resolved_consumer as proof

RUNTIME_ENABLED=False
ROOT_NAME=re.compile(r"defaults119-standalone-[a-f0-9]{24}\Z")
VERSION_PINS={"baseline":proof.BASELINE,"candidate":proof.CANDIDATE}
DEFAULTS_PROJECT="src/Legacy.Maliev.ServiceDefaults/Legacy.Maliev.ServiceDefaults.csproj"
CONTRACTS_PROJECT="src/Legacy.Maliev.CompatibilityContracts/Legacy.Maliev.CompatibilityContracts.csproj"
SOURCE_PROJECT_BLOBS={proof.BASELINE:"b007747c5f73de5105ed0e0bb1be133efd38706a",proof.CANDIDATE:"ea0065691d41634e2fd3e69467ff980f1a288fa6",proof.CONTRACTS:"06654c58e4b9ef94676a9f8d44d89e8cf3c55424"}
SOURCE_COMMON={
 "global.json":"e26c590b529260ecbbd6b6555a196ed1bff1b5de",
 "nuget.config":"765346e5343d46ac83654843869dc06b65b2bdc4",
 "Directory.Build.props":"bb4b2333e69cbf29585b02e3ee5f1e769ad5ba26",
}
SDK_PINS={"net10.0":"10.0.404","net11.0":"11.0.100"}
PUBLIC=proof.PUBLIC_SOURCE
MAX=64*1024*1024

def need(x):
    if not x:raise ValueError("DENIED: standalone proof driver boundary")
def sha(raw):return hashlib.sha256(raw).hexdigest()
def hex40(value):return type(value) is str and re.fullmatch("[a-f0-9]{40}",value) is not None
def hex64(value):return type(value) is str and re.fullmatch("[a-f0-9]{64}",value) is not None
def git_object_hash(kind,raw):
    return hashlib.sha1(kind.encode()+b" "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def safe_relative(p):
    return proof.safe_path(p) and all(s not in (".git","obj","bin") for s in p.split("/"))
def root_scope(workspace,root):
    """Real driver must separately verify actual path ancestry with lstat."""
    need(proof.valid_root(workspace) and proof.valid_root(root))
    p=PurePosixPath(root);need(str(p.parent)==workspace and ROOT_NAME.fullmatch(p.name))
    return p
def owned_scope(root,path):
    p=PurePosixPath(path);need(proof.valid_root(path) and p!=root and root in p.parents)
    return p

def owned_path_read(path,root,kind):
    """Local read-only check; refuses links, nonregular objects and cross-root reads."""
    r=Path(root);p=Path(path)
    need(r.is_absolute() and p.is_absolute() and (p==r or r in p.parents))
    need(str(r)==os.path.normpath(str(r)) and str(p)==os.path.normpath(str(p)))
    for q in (p,*p.parents):
        meta=q.lstat()
        need(not stat.S_ISLNK(meta.st_mode))
    info=p.lstat()
    need(stat.S_ISDIR(info.st_mode) if kind=="dir" else stat.S_ISREG(info.st_mode))
    if kind=="file":
        need(info.st_nlink==1 and info.st_size<=MAX)
        # A future live driver must use openat/no-follow on exclusive scratch paths
        # and immutable read-only inputs; this function does not create/write files.
        fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            actual=os.fstat(fd)
            need(actual.st_dev==info.st_dev and actual.st_ino==info.st_ino and actual.st_size==info.st_size)
            with os.fdopen(fd,"rb",closefd=False) as stream:raw=stream.read(MAX+1)
            need(len(raw)==info.st_size)
            return raw
        finally:os.close(fd)
    return None

def verify_git_snapshot(commit_id,commit_raw,flat_tree,blobs,tree_sha,project_path):
    """Read-only snapshot contract. Actual trusted Git object reader must provide
    exact recursive immutable tree and independent tree readback. Never accept
    caller-provided commit/tree/list as live authority.
    """
    need(commit_id in (*VERSION_PINS.values(),proof.CONTRACTS) and hex40(tree_sha))
    need(type(commit_raw) is bytes and len(commit_raw)<=MAX and git_object_hash("commit",commit_raw)==commit_id)
    headers=commit_raw.split(b"\n\n",1)[0].splitlines()
    trees=[h[5:].decode("ascii") for h in headers if h.startswith(b"tree ")]
    need(trees==[tree_sha])
    if commit_id==proof.CANDIDATE:need([h[7:].decode("ascii") for h in headers if h.startswith(b"parent ")]==[proof.BASELINE])
    return verify_tree_projection(commit_id,tree_sha,flat_tree,blobs,project_path)

def reconstruct_tree(flat):
    """Recompute exact Git trees from raw path/mode/blob entries, including nested dirs.
    No arbitrary claimed projection can be accepted without matching commit tree bytes."""
    need(type(flat) is dict and bool(flat))
    root={}
    for path,entry in flat.items():
        need(safe_relative(path) and all(ord(c)>=32 and c!="\x7f" for c in path))
        parts=path.split("/");cur=root
        for part in parts[:-1]:
            if part not in cur:cur[part]={}
            need(type(cur[part]) is dict);cur=cur[part]
        need(parts[-1] not in cur and type(entry) is dict and set(entry)=={"mode","blob"})
        need(entry["mode"] in ("100644","100755") and hex40(entry["blob"]))
        cur[parts[-1]]=(entry["mode"],entry["blob"])
    def digest(node):
        def order(item):return item[0].encode("utf-8")+(b"/" if type(item[1]) is dict else b"")
        raw=b""
        for name,value in sorted(node.items(),key=order):
            mode,oid=("40000",digest(value)) if type(value) is dict else value
            raw+=mode.encode()+b" "+name.encode("utf-8")+b"\0"+bytes.fromhex(oid)
        return git_object_hash("tree",raw)
    return digest(root)

def verify_tree_projection(commit_id,tree_sha,flat_tree,blobs,project_path):
    need(commit_id in SOURCE_PROJECT_BLOBS and hex40(tree_sha))
    need(type(flat_tree) is dict and bool(flat_tree) and set(flat_tree)==set(blobs))
    need(reconstruct_tree(flat_tree)==tree_sha)
    for p,item in flat_tree.items():
        need(safe_relative(p) and type(item) is dict and set(item)=={"mode","blob"})
        need(item["mode"] in ("100644","100755") and hex40(item["blob"]))
        raw=blobs[p];need(type(raw) is bytes and len(raw)<=MAX and git_object_hash("blob",raw)==item["blob"])
    need(project_path==(CONTRACTS_PROJECT if commit_id==proof.CONTRACTS else DEFAULTS_PROJECT))
    need(flat_tree[project_path]=={"mode":"100644","blob":SOURCE_PROJECT_BLOBS[commit_id]})
    if commit_id!=proof.CONTRACTS:
        for p,blob in SOURCE_COMMON.items():need(flat_tree[p]=={"mode":"100644","blob":blob})
    else:
        need(flat_tree["global.json"]=={"mode":"100644","blob":"e26c590b529260ecbbd6b6555a196ed1bff1b5de"})
        need(flat_tree["nuget.config"]=={"mode":"100644","blob":"765346e5343d46ac83654843869dc06b65b2bdc4"})
        need(flat_tree["Directory.Build.props"]=={"mode":"100644","blob":"316c72ebef099d4505311927b71103554b8ff5e0"})
    return {"commit":commit_id,"tree":tree_sha,"trackedTreeSHA256":sha(json.dumps(flat_tree,sort_keys=True,separators=(",",":")).encode()),"entries":len(flat_tree),"projectBlob":flat_tree[project_path]["blob"]}

def verify_exact_delta(base_map,candidate_map,base_project,candidate_project,parents):
    need(parents==[proof.BASELINE] and set(base_map)==set(candidate_map))
    changed=[p for p in base_map if base_map[p]!=candidate_map[p]]
    need(changed==[DEFAULTS_PROJECT] and base_map[DEFAULTS_PROJECT]["mode"]==candidate_map[DEFAULTS_PROJECT]["mode"]=="100644")
    old=b'<PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />'
    new=b'<PackageReference Include="Microsoft.Bcl.Cryptography" Version="11.0.1" />'
    need(base_project.count(old)==1 and candidate_project==base_project.replace(old,new,1))
    need(git_object_hash("blob",base_project)==SOURCE_PROJECT_BLOBS[proof.BASELINE])
    need(git_object_hash("blob",candidate_project)==SOURCE_PROJECT_BLOBS[proof.CANDIDATE])
    return True

def verify_toolchain(observed):
    """Actual prereq capture separately: owned SDK roots and hashes, exact listings,
    independently authenticated public toolchain provenance required."""
    need(type(observed) is dict and set(observed)=={"sdks","dotnetHostSHA256","runtimes","sourceReadback","egressRestricted","isolatedMounts","sdkManifestSHA256"})
    need(observed["sdks"]==["10.0.404","11.0.100"] and hex64(observed["dotnetHostSHA256"]) and hex64(observed["sdkManifestSHA256"]))
    need(type(observed["runtimes"]) is list and len(set(observed["runtimes"]))==len(observed["runtimes"]))
    # No arbitrary old SDK fallback; actual runtime patch identities recorded and hashed separately.
    for name in ("Microsoft.NETCore.App","Microsoft.AspNetCore.App"):
        for major in (10,11):
            matches=[r for r in observed["runtimes"] if type(r) is str and re.fullmatch(re.escape(name)+r" "+str(major)+r"\.0\.[0-9]+",r)]
            need(len(matches)==1)
    need(observed["sourceReadback"] is True and observed["egressRestricted"] is True and observed["isolatedMounts"] is True)
    return True

def nuget_config(feed=None):
    conf=ET.Element("configuration")
    sources=ET.SubElement(conf,"packageSources");ET.SubElement(sources,"clear")
    if feed is not None:ET.SubElement(sources,"add",key="produced",value=feed)
    ET.SubElement(sources,"add",key="public",value=PUBLIC)
    audit=ET.SubElement(conf,"auditSources");ET.SubElement(audit,"clear")
    ET.SubElement(audit,"add",key="public",value=PUBLIC)
    mapping=ET.SubElement(conf,"packageSourceMapping");ET.SubElement(mapping,"clear")
    if feed is not None:
        src=ET.SubElement(mapping,"packageSource",key="produced")
        ET.SubElement(src,"package",pattern=proof.DEFAULTS)
        ET.SubElement(src,"package",pattern="Legacy.Maliev.CompatibilityContracts")
    src=ET.SubElement(mapping,"packageSource",key="public");ET.SubElement(src,"package",pattern="*")
    return ET.tostring(conf,encoding="utf-8",xml_declaration=True)+b"\n"

def consumer_project(tfm):
    need(tfm in SDK_PINS)
    p=ET.Element("Project",Sdk="Microsoft.NET.Sdk");props=ET.SubElement(p,"PropertyGroup")
    for k,val in {"TargetFramework":tfm,"OutputType":"Library","TreatWarningsAsErrors":"true","NuGetAudit":"true","NuGetAuditMode":"all","NuGetAuditLevel":"low"}.items():ET.SubElement(props,k).text=val
    group=ET.SubElement(p,"ItemGroup");ET.SubElement(group,"PackageReference",Include=proof.DEFAULTS,Version="[1.0.0]")
    return ET.tostring(p,encoding="utf-8",xml_declaration=True)+b"\n"

def global_json(sdk):
    need(sdk in SDK_PINS.values())
    return json.dumps({"sdk":{"version":sdk,"rollForward":"disable"}},sort_keys=True,separators=(",",":")).encode()+b"\n"

def clean_env(root,owned,source=False):
    for p in (str(owned),str(owned/"home"),str(owned/"packages"),str(owned/"tmp")):owned_scope(root,p)
    return {"PATH":str(root/"toolchain")+":/usr/bin:/bin",
            "HOME":str(owned/"home"),"DOTNET_ROOT":str(root/"toolchain"),"DOTNET_CLI_HOME":str(owned/"home"),
            "NUGET_PACKAGES":str(owned/"packages"),"NUGET_HTTP_CACHE_PATH":str(owned/"http-cache"),"TMPDIR":str(owned/"tmp"),
            "DOTNET_CLI_TELEMETRY_OPTOUT":"1","DOTNET_SKIP_FIRST_TIME_EXPERIENCE":"1","DOTNET_NOLOGO":"1",
            "MSBUILDDISABLENODEREUSE":"1","DOTNET_CLI_UI_LANGUAGE":"en-US","LANG":"C.UTF-8","TZ":"UTC",
            "GITHUB_ACTIONS":"false"} # matches original local-source packing path; no inherited credentials/proxy.
@dataclass(frozen=True)
class Step:
    name:str
    argv:tuple
    cwd:str
    env:dict
    log_prefix:str

def plan_commands(workspace,run_root,toolchain):
    root=root_scope(workspace,run_root)
    need(toolchain==str(root/"toolchain"/"dotnet"))
    dot=toolchain
    buildflags=("-warnaserror","-p:TreatWarningsAsErrors=true")
    auditflags=("-p:NuGetAudit=true","-p:NuGetAuditMode=all","-p:NuGetAuditLevel=low")
    steps=[];files={};lane_policies=[]
    def add(name,args,cwd,env,logroot):
        need(args and args[0]==dot and all(type(x) is str and "\n" not in x and "\0" not in x for x in args))
        owned_scope(root,str(cwd));owned_scope(root,str(logroot/name))
        steps.append(Step(name,tuple(args),str(cwd),dict(env),str(logroot/name)))
    for label,head in VERSION_PINS.items():
        lane=root/"pack"/label
        defaults=lane/"source"/"Legacy.Maliev.ServiceDefaults"
        contracts=lane/"source"/"Legacy.Maliev.CompatibilityContracts"
        feed=lane/"produced"; logs=lane/"logs";env=clean_env(root,lane,True)
        env["MalievWorkspaceRoot"]=str(lane/"source")
        config=lane/"NuGet.Config";files[str(config)]=nuget_config()
        # Both repository global.json files are exact source bytes; only the exact SDK pair may be installed.
        for name,src,relative in (("contracts",contracts,CONTRACTS_PROJECT),("defaults",defaults,DEFAULTS_PROJECT)):
            project=str(src/relative)
            add(name+"-sdk",(dot,"--version"),src,env,logs)
            add(name+"-restore",(dot,"restore",project,"--configfile",str(config),"--packages",str(lane/"packages"),*buildflags,*auditflags),src,env,logs)
            add(name+"-build",(dot,"build",project,"--configuration","Release","--no-restore",*buildflags,*auditflags),src,env,logs)
            add(name+"-pack",(dot,"pack",project,"--configuration","Release","--no-build","--no-restore","--output",str(feed)),src,env,logs)
        for tfm,sdk in SDK_PINS.items():
            c=root/"consumer"/label/tfm;logroot=c/"logs"; cenv=clean_env(root,c)
            produced=c/"produced";project=c/"Consumer.csproj";nconfig=c/"NuGet.Config"
            files[str(project)]=consumer_project(tfm);files[str(nconfig)]=nuget_config(str(produced))
            files[str(c/"global.json")]=global_json(sdk)
            files[str(c/"Probe.cs")]=b'public static class Probe { public static System.Type Type => typeof(Maliev.Service.WebApi.WebApiResponseReader); }\n'
            # Copy exact two verified nupkg bytes via owned exclusive files before commands;
            # this plan invokes no filesystem operation or package.
            add("sdk",(dot,"--version"),c,cenv,logroot)
            add("restore",(dot,"restore",str(project),"--configfile",str(nconfig),"--packages",str(c/"packages"),*buildflags,*auditflags),c,cenv,logroot)
            add("build",(dot,"build",str(project),"--configuration","Release","--no-restore",*buildflags,*auditflags),c,cenv,logroot)
            add("inventory",(dot,"list",str(project),"package","--include-transitive","--format","json","--no-restore"),c,cenv,logroot)
            add("audit",(dot,"list",str(project),"package","--vulnerable","--include-transitive","--format","json","--no-restore","--source",PUBLIC),c,cenv,logroot)
            lane_policies.append({"sourceHead":head,"contractsHead":proof.CONTRACTS,"tfm":tfm,"sdk":sdk,
                                "projectPath":str(project),"producedFeed":str(produced),"packagesRoot":str(c/"packages")})
    return steps,files,lane_policies

def verified_plan(workspace,run_root,toolchain,observed):
    verify_toolchain(observed)
    steps,files,lanes=plan_commands(workspace,run_root,toolchain)
    return {"steps":steps,"generated":files,"lanes":lanes,"runtimeAuthorized":False}

def verify_step_against_plan(step,workspace,run_root,toolchain,index):
    """No arbitrary canonical plan supplied by caller. Recompute from fixed recipe."""
    canonical,_,_=plan_commands(workspace,run_root,toolchain)
    need(type(index) is int and 0<=index<len(canonical) and type(step) is Step and step==canonical[index])
    need(step.argv[1] in ("--version","restore","build","pack","list"))
    need(not any(v in step.argv for v in ("run","test","publish","push","migrate","--ignore-failed-sources","-p:NuGetAudit=false")))
    need(not any(k in step.env for k in ("GITHUB_TOKEN","GH_TOKEN","AZURE_ACCESS_TOKEN","AWS_ACCESS_KEY_ID","HTTP_PROXY","HTTPS_PROXY","MSBUILDSDKSPATH","NUGET_CREDENTIALPROVIDERS_PATH")))
    return True

def execute(*_args,**_kwargs):
    """There is no runnable dispatcher. A reviewed separately authorized successor
    must supply isolated executor/egress, bounded source reads and actual receipts."""
    raise RuntimeError("DENIED: standalone private driver; no runtime authorization")
