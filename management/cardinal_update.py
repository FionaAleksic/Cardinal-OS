#!/usr/bin/env python3
"""CUP v1/v2: signed, allowlisted application and network-system transactions."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import zipfile

MAX=4*1024*1024
PROFILE="bastion-f200"
KEY=Path("/usr/share/cardinal/update-public.pem")
ROOT=Path("/")
STORE=Path("/var/lib/cardinal-update")
# Destination paths are fixed in the trusted updater, never supplied by a package.
FILES={
 "management/cardinal_management.py":("usr/local/bin/cardinal-management","usr/local/lib/cardinal/cardinal_management.py"),
 "management/cardinal_auth.py":("usr/local/lib/cardinal/cardinal_auth.py",),
 "management/cardinal_login.py":("usr/local/lib/cardinal/cardinal_login.py",),
 "management/cardinal_ssh.py":("usr/local/bin/cardinal-ssh",),
 "management/cardinal_provision.py":("usr/local/bin/cardinal-provision","usr/local/lib/cardinal/cardinal_provision.py"),
 "management/cardinal_status_banner.py":("usr/local/bin/cardinal-status-banner",),
 "profiles/bastion-f200/web.py":("usr/share/cardinal/profiles/bastion-f200/web.py",),
 "profiles/bastion-f200/navigation.json":("usr/share/cardinal/profiles/bastion-f200/navigation.json",),
 "profiles/bastion-f200/style.css":("usr/share/cardinal/profiles/bastion-f200/style.css",),
 "profiles/bastion-f200/profile.json":("usr/share/cardinal/profiles/bastion-f200/profile.json",),
 "VERSION":("etc/cardinal/version",),
}

# System scope is deliberately bounded. No updater, recovery unit, SSH unit,
# package manager, kernel, credential files or arbitrary destination paths.
UNIT_SOURCE="build/iso-builder/config/includes.chroot/etc/systemd/system/cardinal-interface.service"
SYSTEM_FILES={
 "networking/cardinal_interface.py":("usr/local/bin/cardinal-interface",),
 "networking/cardinal_dhcp.py":("usr/local/lib/cardinal/cardinal_dhcp.py",),
 UNIT_SOURCE:("etc/systemd/system/cardinal-interface.service",),
}
OPTIONAL_FILES={
 "networking/cardinal_routing.py":("usr/local/lib/cardinal/cardinal_routing.py",),
 "networking/cardinal_firewall.py":("usr/local/lib/cardinal/cardinal_firewall.py",),
 "networking/cardinal_nat.py":("usr/local/lib/cardinal/cardinal_nat.py",),
 "networking/cardinal_dns.py":("usr/local/lib/cardinal/cardinal_dns.py",),
 "networking/cardinal_bridge.py":("usr/local/lib/cardinal/cardinal_bridge.py",),
}
GATE=Path("/run/cardinal-update/network-maintenance")
NETWORK_STATE=Path("/run/cardinal-interface/status.json")
DHCP_STATE=Path("/run/cardinal-interface/dhcp-status.json")
ALL_FILES={**FILES,**SYSTEM_FILES,**OPTIONAL_FILES}
DESTS={dst for dests in ALL_FILES.values() for dst in dests}
NETWORK_DESTS={dst for dests in {**SYSTEM_FILES,**OPTIONAL_FILES}.values() for dst in dests}

def package_files(m):
    if not isinstance(m,dict) or set(m)!={"schema","profile","base","version","files","scope"} or m["profile"]!=PROFILE or not isinstance(m["files"],dict) or type(m["schema"])!=int:
        raise ValueError("Wrong manifest")
    names=set(m["files"])
    if m["schema"] in (1,2) and m["scope"]=="application" and names==set(FILES):
        return FILES
    if m["schema"]==2 and m["scope"]=="system" and set(FILES)|set(SYSTEM_FILES)<=names<=set(ALL_FILES):
        return {n:ALL_FILES[n] for n in ALL_FILES if n in names}
    raise ValueError("Unsupported scope or component set")

def validate_unit(raw):
    # A signed system package may tune this existing service, not replace
    # the fixed executable, add shell hooks or alter recovery dependencies.
    expected={
      "Unit":{"After":"network.target cardinal-network-bootstrap.service cardinal-update-recovery.service","Requires":"cardinal-update-recovery.service"},
      "Service":{"Type":"simple","ExecStart":"/usr/local/bin/cardinal-interface","RuntimeDirectory":"cardinal-interface","RuntimeDirectoryMode":"0755","StateDirectory":"cardinal-interface","StateDirectoryMode":"0700","RuntimeDirectoryPreserve":"yes","UMask":"0077","Restart":"on-failure"},
      "Install":{"WantedBy":"multi-user.target"},
    }
    allowed={"Unit":{"Description"},"Service":{"RestartSec","TimeoutStartSec","TimeoutStopSec"},"Install":set()}
    result={k:{} for k in expected}
    section=None
    text=raw.decode("utf-8").replace("\r\n","\n")
    if any(ord(c)<32 and c!="\n" for c in text):raise ValueError("Invalid unit control character")
    for line in text.split("\n"):
        if not line or line.startswith("#"):continue
        if line.startswith("[") and line.endswith("]"):
            section=line[1:-1]
            if section not in expected:raise ValueError("Unexpected unit section")
            continue
        if section is None or "=" not in line or "\\" in line or line!=line.strip():raise ValueError("Invalid unit syntax")
        k,v=line.split("=",1)
        if k in result[section] or k not in expected[section] and k not in allowed[section]:raise ValueError("Unapproved unit directive")
        if k in expected[section] and v!=expected[section][k]:raise ValueError("Critical unit setting changed")
        if k in ("RestartSec","TimeoutStartSec","TimeoutStopSec") and not re.fullmatch(r"[1-9][0-9]{0,2}",v):raise ValueError("Invalid service timeout")
        result[section][k]=v
    for section,fields in expected.items():
        if not fields.keys()<=result[section].keys():raise ValueError("Missing critical unit setting")
    if "RestartSec" not in result["Service"]:raise ValueError("Missing service restart interval")

def fresh(path,since=0):
    import time
    s=json.loads(path.read_text())
    if not since<=s["updated"]<=time.time() or time.time()-s["updated"]>8:raise ValueError("Service status stale")
    return s

def network_health(since=0):
    n=fresh(NETWORK_STATE,since);d=fresh(DHCP_STATE,since)
    if n.get("pending"):raise ValueError("Finish the network trial before updating")
    saved={c["name"]:c for c in n["saved"]}
    active={c["name"]:c for c in n["committed"]}
    if saved!=active:raise ValueError("Saved interfaces not fully restored")
    observed={x["name"]:x for x in n["inventory"]}
    # Inventory must exist even when no data port is configured.
    if not any(x.get("protected") and x.get("up") and x.get("addresses") for x in observed.values()):
        raise ValueError("Management interface unavailable")
    for name,c in active.items():
        x=observed.get(name,{})
        if x.get("protected") or not x.get("up") or x.get("mac")!=c["mac"] or c["address"] not in x.get("addresses",[]) or x.get("mtu")!=c["mtu"]:
            raise ValueError("Live interface does not match confirmed state")
    pools=sorted(p["name"] for p in d["pools"])
    if pools!=sorted(d["active"]) or bool(pools)!=d["running"]:raise ValueError("DHCP service degraded")
    return True

def wait_network(since,seconds=60):
    import time
    end=time.monotonic()+seconds
    last="No network status"
    while time.monotonic()<end:
        try:return network_health(since)
        except (OSError,ValueError,TypeError,KeyError) as exc:last=str(exc)
        time.sleep(1)
    raise RuntimeError("Network health check failed: "+last)

def systemctl(*args):
    subprocess.run(["systemctl",*args],check=True,timeout=90)

def gate():
    import time
    atomic(GATE,b"maintenance\n",0o600)
    # Require a report produced after the gate was installed: any already
    # executing interface transaction must have completed before mutation.
    wait_network(time.time(),seconds=12)

def stop_network():
    systemctl("stop","cardinal-interface.service")

def start_network():
    import time
    start=time.time()
    systemctl("daemon-reload")
    systemctl("start","cardinal-interface.service")
    wait_network(start)
    systemctl("is-active","--quiet","cardinal-interface.service")

def clear_gate():
    GATE.unlink(missing_ok=True)

def version(v):
    if not isinstance(v,str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-dev",v):
        raise ValueError("Invalid version")
    return tuple(map(int,v[:-4].split(".")))

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify_signature(raw,sig,key=KEY,openssl="openssl"):
    with tempfile.TemporaryDirectory() as tmp:
        a,b=Path(tmp)/"manifest",Path(tmp)/"signature"
        a.write_bytes(raw);b.write_bytes(sig)
        subprocess.run([openssl,"dgst","-sha256","-verify",str(key),"-signature",str(b),str(a)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)

def inspect_package(raw,current,key=KEY,openssl="openssl"):
    if len(raw)>MAX: raise ValueError("Package too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        items=z.infolist()
        names=[i.filename for i in items]
        if len(names)!=len(set(names)) or not {"manifest.json","manifest.sig"}<=set(names) or not set(names)<={"manifest.json","manifest.sig",*ALL_FILES}:
            raise ValueError("Unexpected package entries")
        if sum(i.file_size for i in items)>MAX or any(stat.S_ISLNK(i.external_attr>>16) for i in items):
            raise ValueError("Invalid package size or link")
        manifest=z.read("manifest.json")
        verify_signature(manifest,z.read("manifest.sig"),key,openssl)
        m=json.loads(manifest)
        mapping=package_files(m)
        if m["base"]!=current or version(m["version"])<=version(current):
            raise ValueError("Package requires exact base version and a newer target")
        if m["schema"]==2 and version(current)<(0,1,19):
            raise ValueError("CUP v2 requires the 0.1.19-dev baseline or newer")
        if set(names)!={"manifest.json","manifest.sig",*mapping}:raise ValueError("Incomplete package")
        data={name:z.read(name) for name in mapping}
        if any(sha(data[n])!=m["files"][n] for n in mapping):raise ValueError("File checksum mismatch")
        if UNIT_SOURCE in data:validate_unit(data[UNIT_SOURCE])
        if data["VERSION"].decode().strip()!=m["version"]: raise ValueError("Version mismatch")
        for n,b in data.items():
            if n.endswith(".py"): compile(b,n,"exec")
            if n.endswith(".json"): json.loads(b)
        return m,data

def atomic(path,data,mode):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".cardinal-update-")
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,mode)
        os.replace(tmp,path)
        # Flush directory entry for recovery after power loss.
        if os.name!="nt":
            d=os.open(path.parent,os.O_RDONLY)
            try: os.fsync(d)
            finally: os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def status(state,**kw):
    atomic(STORE/"status.json",canonical({"state":state,**kw}),0o644)

def installed():
    if (ROOT/"etc/cardinal/profile").read_text().strip()!=PROFILE:
        raise ValueError("Unsupported profile")
    return (ROOT/"etc/cardinal/version").read_text().strip()

def restart():
    import time
    since=time.time()
    subprocess.run(["systemctl","restart","cardinal-web.service"],check=True,timeout=30)
    for _ in range(20):
        try:
            state=json.loads(Path("/run/cardinal-web/status.json").read_text())
            if state.get("reason")=="listening" and since<=state["updated"] and 0<=time.time()-state["updated"]<5: break
        except (OSError,ValueError,KeyError,TypeError): pass
        time.sleep(1)
    else: raise RuntimeError("Updated web service did not become ready")
    subprocess.run(["systemctl","start","cardinal-banner.service"],check=False,timeout=10)
    # SSH is deliberately not restarted: existing recovery session remains available.
    subprocess.run(["systemctl","is-active","--quiet","cardinal-web.service"],check=True,timeout=10)


def backup_path():
    return STORE/"previous.zip"

def file_mode(dst):
    return 0o755 if dst.startswith("usr/local/bin/") else 0o644

def target_path(dst):
    if dst not in DESTS:raise ValueError("Unapproved destination")
    p=ROOT/dst
    if p.is_symlink() or (p.exists() and not p.is_file()):
        raise ValueError("Unexpected destination type")
    return p

def make_backup(mapping=None,scope="application",base=None):
    mapping=FILES if mapping is None else mapping
    records={}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for dests in mapping.values():
            for dst in dests:
                p=target_path(dst)
                if p.exists():
                    b=p.read_bytes()
                    mode=file_mode(dst) if os.name=="nt" else stat.S_IMODE(p.stat().st_mode)
                    if mode not in (0o644,0o755,0o600,0o700):raise ValueError("Unsupported installed file mode")
                    records[dst]={"present":True,"mode":mode,"sha256":sha(b)}
                    z.writestr(dst,b)
                else:
                    if dst not in {d for paths in OPTIONAL_FILES.values() for d in paths}:raise ValueError("Required installed file missing: "+dst)
                    records[dst]={"present":False}
        z.writestr("backup.json",canonical({"schema":2,"scope":scope,"base":base,"records":records}))
    atomic(backup_path(),buf.getvalue(),0o600)

def backup_metadata(z):
    names=z.namelist()
    if len(names)!=len(set(names)):raise ValueError("Duplicate backup entries")
    if "backup.json" not in names:
        # Legacy application-only local archive.
        expected={d for paths in FILES.values() for d in paths}
        if set(names)!=expected:raise ValueError("Invalid legacy backup")
        return {"schema":1,"scope":"application","base":None,"records":{n:{"present":True,"mode":file_mode(n),"sha256":sha(z.read(n))} for n in expected}}
    m=json.loads(z.read("backup.json"))
    if set(m)!={"schema","scope","base","records"} or m["schema"]!=2 or m["scope"] not in ("application","system"):raise ValueError("Invalid backup manifest")
    paths=set(m["records"]);app={d for paths in FILES.values() for d in paths}
    if not app<=paths<=DESTS or (m["scope"]=="application" and paths!=app) or (m["scope"]=="system" and not {d for paths in SYSTEM_FILES.values() for d in paths}<=paths):
        raise ValueError("Invalid backup scope")
    present=set()
    optional={d for paths in OPTIONAL_FILES.values() for d in paths}
    for dst,r in m["records"].items():
        if r=={"present":False}:
            if dst not in optional:raise ValueError("Missing mandatory backup file")
        elif set(r)=={"present","mode","sha256"} and r["present"] is True and type(r["mode"]) is int and r["mode"] in (0o644,0o755,0o600,0o700):
            present.add(dst)
            if sha(z.read(dst))!=r["sha256"]:raise ValueError("Corrupt backup file")
        else:raise ValueError("Invalid backup entry")
    if set(names)!=(present|{"backup.json"}):raise ValueError("Unexpected backup file")
    return m

def restore(restart_services=True):
    with zipfile.ZipFile(backup_path()) as z:
        m=backup_metadata(z)
        for dst,r in m["records"].items():
            p=target_path(dst)
            if r["present"]:atomic(p,z.read(dst),r["mode"])
            else:
                p.unlink(missing_ok=True)
                if os.name!="nt" and p.parent.exists():
                    fd=os.open(p.parent,os.O_RDONLY)
                    try:os.fsync(fd)
                    finally:os.close(fd)
    if m["scope"]=="system":
        if restart_services:start_network()
        else:systemctl("daemon-reload")
    if restart_services:restart()

def previous_metadata():
    with zipfile.ZipFile(backup_path()) as z:return backup_metadata(z)

def recover(restart_services=True):
    if (STORE/"pending").exists():
        m=previous_metadata()
        if m["scope"]=="system" and restart_services:
            atomic(GATE,b"maintenance\n",0o600)
            stop_network()
        restore(restart_services)
        finish_pending()
        clear_gate()
        status("recovered",message="Interrupted update restored from backup")
    elif restart_services:
        clear_gate()

def finish_pending():
    (STORE/"pending").unlink(missing_ok=True)
    if os.name!="nt":
        fd=os.open(STORE,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)

def apply(raw):
    recover()
    current=installed()
    m,data=inspect_package(raw,current)
    mapping=package_files(m)
    system=m["scope"]=="system"
    pending=False
    try:
        if system:gate()
        make_backup(mapping,m["scope"],current)
        atomic(STORE/"pending",canonical({"base":current,"target":m["version"],"scope":m["scope"]}),0o600)
        pending=True
        status("installing",target=m["version"],scope=m["scope"])
        if system:stop_network()
        for src,dests in mapping.items():
            for dst in dests:
                atomic(target_path(dst),data[src],file_mode(dst))
        if system:start_network()
        restart()
        if system:network_health()
        finish_pending()
        pending=False
        if system:clear_gate()
        status("installed",version=m["version"],previous=current,scope=m["scope"])
    except Exception:
        if pending:recover()
        elif system:clear_gate()
        raise

def rollback():
    installed()
    recover()
    if not backup_path().is_file():raise ValueError("No previous version")
    m=previous_metadata()
    if m["base"]==installed():raise ValueError("Already at previous version")
    system=m["scope"]=="system"
    try:
        if system:gate()
        atomic(STORE/"pending",canonical({"rollback":True,"scope":m["scope"]}),0o600)
        if system:stop_network()
        restore()
        finish_pending()
        if system:clear_gate()
        status("rolled-back",version=installed(),scope=m["scope"])
    except Exception:
        # Leave journal and gate if restoration itself failed; retry recovery locally.
        if not (STORE/"pending").exists() and system:clear_gate()
        raise

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=["install","rollback","recover","recover-boot","check"])
    parser.add_argument("package",nargs="?")
    args=parser.parse_args()
    if os.geteuid()!=0: parser.error("Root required")
    STORE.mkdir(mode=0o755,parents=True,exist_ok=True)
    import fcntl
    with (STORE/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            if args.command=="install":
                if not args.package: parser.error("Package required")
                with open(args.package,"rb") as f: apply(f.read(MAX+1))
            elif args.command=="rollback": rollback()
            elif args.command=="recover": recover()
            elif args.command=="recover-boot": recover(False)
            else: print(installed())
        except Exception as exc:
            status("error",message=str(exc)[:300])
            raise SystemExit(str(exc))
if __name__=="__main__": main()
