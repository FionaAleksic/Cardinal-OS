"""CARDINAL shared authentication helpers; no bundled secrets."""
import hashlib
import hmac
import json
import secrets
import ssl
import time
from pathlib import Path
from http.cookies import SimpleCookie, CookieError
ROOT=Path("/etc/cardinal/web-auth")
ROUNDS=600000

def digest(password,salt):
    return hashlib.pbkdf2_hmac("sha256",password.encode(),salt,ROUNDS).hex()

def verify(password,entry):
    try:
        if not isinstance(password,str) or len(password)>256:
            return False
        return hmac.compare_digest(digest(password,bytes.fromhex(entry["salt"])),entry["hash"])
    except (ValueError,KeyError,TypeError):
        return False

def record(password):
    if len(password)<12 or len(password)>256:
        raise ValueError("Password must contain 12-256 characters")
    salt=secrets.token_bytes(32)
    return {"salt":salt.hex(),"hash":digest(password,salt)}

def context(root=None):
    root=ROOT if root is None else root
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(root/"server.crt",root/"server.key")
    return ctx

class Sessions:
    def __init__(self):
        self.items={}
    def prune(self):
        now=time.monotonic()
        self.items={k:v for k,v in self.items.items() if v[0]>now}
    def create(self):
        self.prune()
        if len(self.items)>=128:
            self.items.pop(next(iter(self.items)))
        token=secrets.token_urlsafe(32)
        self.items[token]=(time.monotonic()+1800,secrets.token_urlsafe(32))
        return token
    def get(self,header):
        self.prune()
        try:
            c=SimpleCookie(); c.load(header or "")
            token=c["cardinal_session"].value
            return token,self.items.get(token)
        except (KeyError,ValueError,CookieError):
            return "",None
    def revoke(self,token):
        self.items.pop(token,None)

class Attempts:
    def __init__(self):
        self.times=[]
    def allow(self):
        now=time.monotonic()
        self.times=[t for t in self.times if now-t<60]
        if len(self.times)>=8:
            return False
        self.times.append(now)
        return True
