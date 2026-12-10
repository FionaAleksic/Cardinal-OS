#!/usr/bin/env python3
"""Root worker for fixed, authenticated UI requests; all payloads verified offline."""
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import urllib.request
import zipfile
import time
if __package__:
    from . import cardinal_update as u
else:
    sys.path.insert(0,"/usr/local/lib/cardinal")
    import cardinal_update as u

SOCKET=Path("/run/cardinal-update/control.sock")
REPO="https://github.com/FionaAleksic/Cardinal-OS/releases/download/"
API="https://api.github.com/repos/FionaAleksic/Cardinal-OS/releases?per_page=50"
CANDIDATE=u.STORE/"candidate.cup"
def fetch(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":"CARDINAL-OS-Updater/1","Accept":"application/json" if url==API else "application/octet-stream"})
    class HTTPSOnly(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            if not newurl.startswith("https://"): raise ValueError("Non-HTTPS redirect")
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    with urllib.request.build_opener(HTTPSOnly()).open(req,timeout=15) as response:
        if not response.url.startswith("https://"): raise ValueError("Non-HTTPS redirect")
        data=response.read(limit+1)
    if len(data)>limit: raise ValueError("Download exceeds limit")
    return data

def check():
    current=u.installed()
    CANDIDATE.unlink(missing_ok=True)
    u.status("checking")
    releases=json.loads(fetch(API,2*1024*1024))
    versions=[]
    for r in releases:
        if r.get("draft"): continue
        tag=r.get("tag_name","")
        if not re.fullmatch(r"bastion-f200-v[0-9]+\.[0-9]+\.[0-9]+-dev",tag): continue
        v=tag.removeprefix("bastion-f200-v")
        name=f"CARDINAL-OS-BASTION-F200-v{v}.cup"
        if u.version(v)>u.version(current) and any(a.get("name")==name for a in r.get("assets",[])):
            versions.append((u.version(v),tag,name,v))
    for _,tag,name,v in sorted(versions,reverse=True)[:5]:
        raw=fetch(REPO+tag+"/"+name,u.MAX)
        try: m,_=u.inspect_package(raw,current)
        except (ValueError,subprocess.SubprocessError,zipfile.BadZipFile,KeyError,TypeError): continue
        if m["version"]!=v: continue
        u.atomic(CANDIDATE,raw,0o600)
        u.status("available",target=v,version=current,scope=m["scope"])
        return
    u.status("up-to-date",version=current,message="No compatible signed CUP update found.")

def exact(conn,n):
    b=bytearray()
    while len(b)<n:
        chunk=conn.recv(min(n-len(b),65536))
        if not chunk: raise ValueError("Incomplete request")
        b.extend(chunk)
    return bytes(b)

def main():
    import grp
    import fcntl
    u.STORE.mkdir(mode=0o755,parents=True,exist_ok=True)
    with (u.STORE/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:u.recover()
        except Exception as exc:u.status("error",message="Recovery required: "+str(exc)[:240])
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(str(SOCKET))
        os.chown(SOCKET,0,grp.getgrnam("cardinal-web").gr_gid)
        SOCKET.chmod(0o660)
        server.listen(4)
        while True:
            conn,_=server.accept()
            with conn:
                conn.settimeout(4)
                try:
                    length=struct.unpack("!I",exact(conn,4))[0]
                    if not 1<=length<=u.MAX+1: raise ValueError("Invalid request size")
                    raw=exact(conn,length)
                    op=raw[:1]
                    if op not in (b"C",b"I",b"R",b"U") or (op!=b"U" and len(raw)!=1):
                        raise ValueError("Invalid request")
                    conn.sendall(b"OK")
                except (OSError,ValueError):
                    continue
            with (u.STORE/"lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                try:
                    if op==b"C": check()
                    elif op==b"I":
                        with CANDIDATE.open("rb") as f: u.apply(f.read(u.MAX+1))
                        CANDIDATE.unlink(missing_ok=True)
                    elif op==b"U": u.apply(raw[1:])
                    else: u.rollback()
                except Exception as exc:
                    u.status("error",message=str(exc)[:300])
if __name__=="__main__":main()
