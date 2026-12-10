#!/usr/bin/env python3
"""Restricted IPv4 runtime transactions for unused, non-management Ethernet NICs."""
import argparse
import ipaddress as ip
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import time

ROOT=Path("/run/cardinal-interface")
MGMT=Path("/etc/cardinal/management-interface")
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
MAC=re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}\Z")
TIMEOUT=90

def atomic(path,data,mode=0o600):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,mode);os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def command(*args):
    return subprocess.check_output(args,text=True,timeout=4,stderr=subprocess.PIPE)

def request_config(req):
    if set(req)!={"action","name","mac","role","address","mtu"}:raise ValueError("Invalid request fields")
    name,mac,role=req["name"],req["mac"],req["role"]
    if not isinstance(name,str) or not NAME.fullmatch(name) or name=="lo" or not isinstance(mac,str) or not MAC.fullmatch(mac):
        raise ValueError("Invalid NIC identity")
    if role not in ("LAN","WAN","DMZ","OPT"):raise ValueError("Invalid role")
    if not isinstance(req["address"],str) or "/" not in req["address"]:raise ValueError("IPv4 prefix required")
    addr=ip.IPv4Interface(req["address"])
    if not 8<=addr.network.prefixlen<=30 or addr.ip in (addr.network.network_address,addr.network.broadcast_address) or addr.ip.is_loopback or addr.ip.is_link_local or addr.ip.is_multicast or addr.ip.is_unspecified or addr.ip.is_reserved:
        raise ValueError("Invalid IPv4 host address")
    mtu=req["mtu"]
    if type(mtu)!=int or not 1280<=mtu<=9000:raise ValueError("MTU must be 1280-9000")
    return {"name":name,"mac":mac,"role":role,"address":str(addr),"mtu":mtu}

class Linux:
    def links(self):
        return json.loads(command("ip","-j","address","show"))
    def routes(self):
        return json.loads(command("ip","-j","-4","route","show","table","all"))
    def management(self):
        cfg=json.loads(MGMT.read_text())
        name,mac=cfg["interface"],cfg["mac"]
        if not NAME.fullmatch(name) or not MAC.fullmatch(mac):raise ValueError("Invalid management identity")
        if not any(x.get("ifname")==name and x.get("address")==mac for x in self.links()):
            raise ValueError("Management NIC identity unavailable")
        return name,mac
    def identity(self,cfg):
        mgmt,mac=self.management()
        if cfg["name"]==mgmt or cfg["mac"]==mac:raise ValueError("Management interface is protected")
        links=self.links()
        matches=[x for x in links if x.get("ifname")==cfg["name"] and x.get("address")==cfg["mac"]]
        if len(matches)!=1 or sum(x.get("address")==cfg["mac"] for x in links)!=1:
            raise ValueError("NIC missing, duplicated, or MAC changed")
        link=matches[0]
        if link.get("link_type")!="ether" or not (Path("/sys/class/net")/cfg["name"]/"device").exists() or link.get("master"):
            raise ValueError("Only independent physical or VM Ethernet NICs are supported")
        return link
    def snapshot(self,cfg):
        link=self.identity(cfg)
        # Fail closed for other network managers; ifupdown remains the management owner.
        for service in ("NetworkManager.service","systemd-networkd.service","dhcpcd.service"):
            r=subprocess.run(["systemctl","is-active","--quiet",service],timeout=4)
            if r.returncode not in (3,4):raise ValueError("Other network manager active or indeterminate")
        r=subprocess.run(["ifquery",cfg["name"]],capture_output=True,timeout=4)
        if r.returncode!=1:raise ValueError("NIC already configured or ifquery failed")
        if "UP" in link.get("flags",[]) or link.get("addr_info"):
            raise ValueError("NIC must be administratively down and address-free")
        routes=self.routes()
        net=ip.IPv4Interface(cfg["address"]).network
        for other in self.links():
            for a in other.get("addr_info",[]):
                if a.get("family")=="inet" and net.overlaps(ip.IPv4Interface(f'{a["local"]}/{a["prefixlen"]}').network):
                    raise ValueError("Subnet overlaps existing interface")
        for r in routes:
            if r.get("dev")==cfg["name"]:raise ValueError("NIC already has routes")
            dst=r.get("dst","default")
            if dst not in ("default","0.0.0.0/0") and net.overlaps(ip.IPv4Network(dst,strict=False)):
                raise ValueError("Subnet overlaps existing route")
        path=Path("/proc/sys/net/ipv6/conf")/cfg["name"]/"disable_ipv6"
        ipv6=path.read_text().strip() if path.exists() else None
        if ipv6 not in (None,"0","1"):raise ValueError("IPv6 state unavailable")
        return {"mtu":link["mtu"],"ipv6":ipv6}
    def ipv6(self,cfg,value):
        if value is not None:
            (Path("/proc/sys/net/ipv6/conf")/cfg["name"]/"disable_ipv6").write_text(value+"\n")
    def apply(self,cfg,snapshot):
        self.identity(cfg)
        n=cfg["name"]
        self.ipv6(cfg,"1" if snapshot["ipv6"] is not None else None)
        command("ip","link","set","dev",n,"mtu",str(cfg["mtu"]))
        command("ip","address","add",cfg["address"],"dev",n)
        command("ip","link","set","dev",n,"up")
        link=self.identity(cfg)
        if "UP" not in link.get("flags",[]) or link.get("mtu")!=cfg["mtu"] or not self.has_address(link,cfg):raise ValueError("NIC verification failed")
    @staticmethod
    def has_address(link,cfg):
        return any(a.get("family")=="inet" and f'{a["local"]}/{a["prefixlen"]}'==cfg["address"] for a in link.get("addr_info",[]))
    def restore(self,cfg,snapshot):
        link=self.identity(cfg)
        n=cfg["name"]
        # Never flush addresses or routes; refuse if another manager has claimed the NIC.
        if any(a.get("family")!="inet" or f'{a["local"]}/{a["prefixlen"]}'!=cfg["address"] for a in link.get("addr_info",[])):
            raise ValueError("Foreign address detected; local recovery required")
        if any(r.get("dev")==n and r.get("protocol")!="kernel" for r in self.routes()):
            raise ValueError("Foreign route detected; local recovery required")
        if self.has_address(link,cfg):command("ip","address","del",cfg["address"],"dev",n)
        command("ip","link","set","dev",n,"down")
        command("ip","link","set","dev",n,"mtu",str(snapshot["mtu"]))
        self.ipv6(cfg,snapshot["ipv6"])
    def inventory(self):
        management=self.management()
        return [{"name":x["ifname"],"mac":x.get("address",""),"mtu":x.get("mtu"),"up":"UP" in x.get("flags",[]),"carrier":"LOWER_UP" in x.get("flags",[]),"protected":x["ifname"]==management[0] or x.get("address")==management[1],"physical":(Path("/sys/class/net")/x["ifname"]/"device").exists(),"addresses":[f'{a["local"]}/{a["prefixlen"]}' for a in x.get("addr_info",[]) if a.get("family") in ("inet","inet6")]} for x in self.links() if x.get("link_type")=="ether" and NAME.fullmatch(x["ifname"])]

class Engine:
    def __init__(self,root,backend,clock=time.monotonic):
        self.root=root;self.backend=backend;self.clock=clock
        self.path=root/"journal.json"
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {"pending":None,"committed":{}}
        self.message="Ready"
    def save(self):
        atomic(self.path,self.state)
    def rollback(self):
        pending=self.state["pending"]
        if pending:
            self.backend.restore(pending["config"],pending["snapshot"])
            self.state["pending"]=None
            self.save()
            self.message="Trial rolled back"
    def recover(self):
        if self.state["pending"]:self.rollback()
    def tick(self):
        p=self.state["pending"]
        if p and self.clock()>=p["deadline"]:self.rollback()
    def act(self,req):
        self.tick()
        op=req.get("action")
        if op=="apply":
            if self.state["pending"]:raise ValueError("Confirm or roll back the current trial first")
            cfg=request_config(req)
            if cfg["name"] in self.state["committed"]:raise ValueError("Release the managed port before reconfiguring")
            snap=self.backend.snapshot(cfg)
            self.state["pending"]={"config":cfg,"snapshot":snap,"deadline":self.clock()+TIMEOUT}
            self.save()
            try:self.backend.apply(cfg,snap)
            except Exception:
                self.rollback()
                raise
            self.message="Trial active; confirm within 90 seconds"
        elif op in ("commit","rollback"):
            if set(req)!={"action"} or not self.state["pending"]:raise ValueError("No active trial")
            if op=="rollback":self.rollback()
            else:
                p=self.state["pending"];link=self.backend.identity(p["config"])
                if "UP" not in link.get("flags",[]) or link.get("mtu")!=p["config"]["mtu"] or not Linux.has_address(link,p["config"]):raise ValueError("Trial no longer matches live settings")
                self.state["committed"][p["config"]["name"]]=p
                self.state["pending"]=None;self.save()
                self.message="Confirmed until reboot"
        elif op=="release":
            if set(req)!={"action","name"} or self.state["pending"]:raise ValueError("Invalid release")
            name=req["name"]
            if name not in self.state["committed"]:raise ValueError("Port not managed")
            p=self.state["committed"][name]
            self.backend.restore(p["config"],p["snapshot"])
            del self.state["committed"][name];self.save()
            self.message="Port released"
        else:raise ValueError("Unknown action")
    def publish(self):
        try: inventory=self.backend.inventory()
        except Exception:inventory=[]
        p=self.state["pending"]
        atomic(self.root/"status.json",{"inventory":inventory,"pending":None if not p else {"config":p["config"],"seconds":max(0,int(p["deadline"]-self.clock()))},"committed":[p["config"] for p in self.state["committed"].values()],"message":self.message,"updated":time.time()},0o644)

def read_exact(conn,n):
    out=bytearray()
    while len(out)<n:
        b=conn.recv(n-len(out))
        if not b:raise ValueError("Incomplete request")
        out.extend(b)
    return bytes(out)

def main():
    import grp
    engine=Engine(ROOT,Linux())
    try:engine.recover()
    except Exception:engine.message="Pending recovery failed; local console required"
    path=ROOT/"control.sock";path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(str(path));os.chown(path,0,grp.getgrnam("cardinal-web").gr_gid);path.chmod(0o660)
        server.listen(4);server.settimeout(1)
        while True:
            try:engine.tick()
            except Exception:engine.message="Automatic rollback failed; local console required"
            engine.publish()
            try:conn,_=server.accept()
            except socket.timeout:continue
            with conn:
                conn.settimeout(2)
                try:
                    n=struct.unpack("!I",read_exact(conn,4))[0]
                    if not 1<=n<=4096:raise ValueError("Invalid request size")
                    req=json.loads(read_exact(conn,n))
                    if not isinstance(req,dict):raise ValueError("Invalid request")
                    engine.act(req)
                    reply={"ok":True,"message":engine.message}
                except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as exc:
                    reply={"ok":False,"message":str(exc)[:240]}
                    engine.message=reply["message"]
                engine.publish()
                try:conn.sendall(json.dumps(reply).encode()+b"\n")
                except OSError:pass

if __name__=="__main__":main()
