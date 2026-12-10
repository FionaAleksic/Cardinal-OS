#!/usr/bin/env python3
"""Create canonical manifest and assemble a signed update; private key stays off GitHub."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile
repo=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo))
from management import cardinal_update as u

def contents():
    # Match the LF-normalized source checked out by CI, including text on Windows.
    return {n:(repo/n).read_text(encoding="utf-8").encode("utf-8") for n in u.FILES}

def manifest(data,base):
    return u.canonical({"schema":1,"profile":u.PROFILE,"scope":"application","base":base,
                        "version":data["VERSION"].decode().strip(),"files":{n:u.sha(b) for n,b in data.items()}})

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["manifest","package"])
    p.add_argument("--out",required=True)
    p.add_argument("--openssl",default="openssl")
    a=p.parse_args()
    if (repo/"updates/iso-only").exists():
        raise SystemExit("This release requires ISO installation; no compatible CUP")
    data=contents()
    base=(repo/"updates/base.txt").read_text().strip()
    raw=manifest(data,base)
    out=Path(a.out)
    if a.mode=="manifest":
        out.write_bytes(raw)
        return
    signature=(repo/"updates/manifest.sig").read_bytes()
    key=repo/"updates/public.pem"
    u.verify_signature(raw,signature,key,a.openssl)
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",raw);z.writestr("manifest.sig",signature)
        for n,b in data.items():z.writestr(n,b)
    u.inspect_package(out.read_bytes(),base,key,a.openssl)
if __name__=="__main__":main()
