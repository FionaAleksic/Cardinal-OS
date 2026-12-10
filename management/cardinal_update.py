#!/usr/bin/env python3
"""Signed, application-only CARDINAL updates. No arbitrary archive extraction."""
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
        if len(names)!=len(set(names)) or set(names)!={"manifest.json","manifest.sig",*FILES}:
            raise ValueError("Unexpected package entries")
        if sum(i.file_size for i in items)>MAX or any(stat.S_ISLNK(i.external_attr>>16) for i in items):
            raise ValueError("Invalid package size or link")
        manifest=z.read("manifest.json")
        verify_signature(manifest,z.read("manifest.sig"),key,openssl)
        m=json.loads(manifest)
        if set(m)!={"schema","profile","base","version","files","scope"} or m["schema"]!=1 or m["profile"]!=PROFILE or m["scope"]!="application":
            raise ValueError("Wrong package profile or schema")
        if m["base"]!=current or version(m["version"])<=version(current):
            raise ValueError("Package requires exact base version and a newer target")
        if set(m["files"])!=set(FILES): raise ValueError("Incomplete manifest")
        data={name:z.read(name) for name in FILES}
        if any(sha(data[n])!=m["files"][n] for n in FILES): raise ValueError("File checksum mismatch")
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
    subprocess.run(["systemctl","restart","cardinal-web.service"],check=True,timeout=30)
    for _ in range(20):
        try:
            state=json.loads(Path("/run/cardinal-web/status.json").read_text())
            if state.get("reason")=="listening" and 0<=time.time()-state["updated"]<5: break
        except (OSError,ValueError,KeyError,TypeError): pass
        time.sleep(1)
    else: raise RuntimeError("Updated web service did not become ready")
    subprocess.run(["systemctl","start","cardinal-banner.service"],check=False,timeout=10)
    # SSH is deliberately not restarted: existing recovery session remains available.
    subprocess.run(["systemctl","is-active","--quiet","cardinal-web.service"],check=True,timeout=10)

def backup_path():
    return STORE/"previous.zip"

def make_backup():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for dests in FILES.values():
            for dst in dests:
                z.writestr(dst,(ROOT/dst).read_bytes())
    atomic(backup_path(),buf.getvalue(),0o600)

def restore(restart_services=True):
    with zipfile.ZipFile(backup_path()) as z:
        for dests in FILES.values():
            for dst in dests:
                atomic(ROOT/dst,z.read(dst),0o755 if dst.startswith("usr/local/bin/") else 0o644)
    if restart_services: restart()

def recover(restart_services=True):
    if (STORE/"pending").exists():
        restore(restart_services)
        (STORE/"pending").unlink()
        status("recovered",message="Interrupted update restored from backup")

def apply(raw):
    recover()
    current=installed()
    m,data=inspect_package(raw,current)
    make_backup()
    atomic(STORE/"pending",canonical({"base":current,"target":m["version"]}),0o600)
    status("installing",target=m["version"])
    try:
        for src,dests in FILES.items():
            for dst in dests:
                atomic(ROOT/dst,data[src],0o755 if dst.startswith("usr/local/bin/") else 0o644)
        restart()
    except Exception:
        recover()
        raise
    (STORE/"pending").unlink()
    status("installed",version=m["version"],previous=current)

def rollback():
    installed()
    recover()
    if not backup_path().is_file(): raise ValueError("No previous application version")
    atomic(STORE/"pending",b"rollback",0o600)
    restore()
    (STORE/"pending").unlink()
    status("rolled-back",version=installed())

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
