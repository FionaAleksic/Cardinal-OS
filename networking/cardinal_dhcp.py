#!/usr/bin/env python3
"""Kea DHCPv4 supervisor; only explicitly confirmed CARDINAL LAN/DMZ ports."""
import csv
import ipaddress as ip
import json
import os
from pathlib import Path
import re
import subprocess
import time

MAC=re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}\Z")
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
MAX_POOLS=8
MAX_RESERVATIONS=128

def address(value):
    if not isinstance(value,str):raise ValueError("IPv4 string required")
    a=ip.IPv4Address(value)
    if a.is_multicast or a.is_unspecified or a.is_loopback or a.is_link_local or a.is_reserved:raise ValueError("Invalid IPv4 address")
    return a

def normalize(req,cfg,old=None):
    if set(req)!={"action","name","start","end","lease","dns"}:raise ValueError("Invalid pool fields")
    if req["name"]!=cfg["name"] or cfg["role"] not in ("LAN","DMZ"):raise ValueError("Only confirmed LAN/DMZ interfaces")
    net=ip.IPv4Interface(cfg["address"]);start,end=address(req["start"]),address(req["end"])
    if not net.network.network_address<start<=end<net.network.broadcast_address or start<=net.ip<=end:
        raise ValueError("Pool outside subnet or contains interface address")
    if int(net.network.network_address)==0:raise ValueError("Unsupported zero subnet ID")
    if int(end)-int(start)+1>4096:raise ValueError("Pool limit 4096 addresses")
    lease=req["lease"]
    if type(lease)!=int or not 60<=lease<=604800:raise ValueError("Lease must be 60-604800 seconds")
    dns=req["dns"]
    if not isinstance(dns,list) or len(dns)>3:raise ValueError("Up to three DNS servers")
    dns=[str(address(v)) for v in dns]
    if len(set(dns))!=len(dns):raise ValueError("Duplicate DNS server")
    reservations=(old or {}).get("reservations",{})
    pool={"name":cfg["name"],"identity":cfg.copy(),"start":str(start),"end":str(end),"lease":lease,"dns":dns,"reservations":reservations}
    for mac,a in reservations.items():reservation(pool,mac,a)
    return pool

def reservation(pool,mac,addr):
    if not isinstance(mac,str) or not MAC.fullmatch(mac) or mac in ("00:00:00:00:00:00","ff:ff:ff:ff:ff:ff") or int(mac[:2],16)&1:
        raise ValueError("Unicast MAC required")
    net=ip.IPv4Interface(pool["identity"]["address"]);a=address(addr)
    if not net.network.network_address<a<net.network.broadcast_address or a==net.ip or ip.IPv4Address(pool["start"])<=a<=ip.IPv4Address(pool["end"]):
        raise ValueError("Reservation must be a usable address outside dynamic pool")
    if any(v==str(a) and k!=mac for k,v in pool["reservations"].items()):raise ValueError("Duplicate reserved IP")
    return str(a)

def render(pools,leasefile,routers=None):
    routers=routers or {}
    subnets=[]
    for name,p in sorted(pools.items()):
        cfg=p["identity"];net=ip.IPv4Interface(cfg["address"])
        # Stable subnet ID across pool edits and reboots (one pool per IPv4 network).
        sid=int(net.network.network_address)
        opts=[{"name":"domain-name-servers","data":", ".join(p["dns"])}] if p["dns"] else []
        if routers.get(name)==cfg:opts.append({"name":"routers","data":str(net.ip)})
        subnets.append({"id":sid,"subnet":str(net.network),"interface":name,"valid-lifetime":p["lease"],
            "pools":[{"pool":p["start"]+" - "+p["end"]}],"option-data":opts,
            "reservations":[{"hw-address":m,"ip-address":a} for m,a in sorted(p["reservations"].items())]})
    return {"Dhcp4":{"interfaces-config":{"interfaces":sorted(pools),"dhcp-socket-type":"raw","service-sockets-require-all":True},
        "lease-database":{"type":"memfile","persist":True,"name":str(leasefile),"lfc-interval":0},
        "valid-lifetime":3600,"host-reservation-identifiers":["hw-address"],
        "reservations-out-of-pool":True,"subnet4":subnets,
        "loggers":[{"name":"kea-dhcp4","output-options":[{"output":"stdout"}],"severity":"INFO"}]}}

def leases(path,pools,now=None):
    now=time.time() if now is None else now
    if not path.exists():return []
    if path.stat().st_size>16*1024*1024:raise ValueError("Lease file exceeds monitor limit")
    last={}
    with path.open(newline="",encoding="utf-8") as f:
        for r in csv.DictReader(f):
            a=r.get("address")
            if a:last[a]=r
    result=[]
    for a,r in last.items():
        try:
            if int(r["expire"])<=now or int(r["valid_lifetime"])<=0 or int(r.get("state","0"))!=0:continue
            addr=ip.IPv4Address(a)
            for name,p in pools.items():
                net=ip.IPv4Interface(p["identity"]["address"]).network
                if addr in net:
                    result.append({"interface":name,"address":a,"mac":r.get("hwaddr","")[:32],"expires":int(r["expire"])})
                    break
        except (ValueError,TypeError,KeyError):continue
    return sorted(result,key=lambda r:ip.IPv4Address(r["address"]))[:4096]

class Kea:
    def __init__(self,root,store):
        self.root=root;self.store=store
        self.config=root/"kea4.json";self.leasefile=store/"leases4.csv";self.proc=None
    def env(self):
        return {**os.environ,"KEA_DHCP_DATA_DIR":str(self.store),"KEA_PIDFILE_DIR":str(self.root),"KEA_LOCKFILE_DIR":str(self.root)}
    def validate(self,config):
        p=self.root/"kea4-check.json"
        p.write_text(json.dumps(config),encoding="utf-8")
        try:subprocess.run(["/usr/sbin/kea-dhcp4","-t",str(p)],check=True,timeout=10,env=self.env(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        finally:p.unlink(missing_ok=True)
    def stop(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
            self.proc=None
    def start(self,config):
        self.config.write_text(json.dumps(config),encoding="utf-8")
        self.proc=subprocess.Popen(["/usr/sbin/kea-dhcp4","-c",str(self.config)],stdin=subprocess.DEVNULL,env=self.env())
        time.sleep(0.7)
        if self.proc.poll() is not None:raise ValueError("Kea exited during startup; see journal")
    def running(self):
        return self.proc is not None and self.proc.poll() is None

class DHCP:
    def __init__(self,engine,atomic,runner=None):
        self.engine=engine;self.atomic=atomic
        self.path=engine.persistent/"dhcp.json"
        self.router_path=engine.persistent/"dhcp-router.json"
        self.routers=json.loads(self.router_path.read_text()) if self.router_path.exists() else {}
        if not isinstance(self.routers,dict):raise ValueError("Invalid DHCP router settings")
        self.runner=runner or Kea(engine.root,engine.persistent)
        self.pools=json.loads(self.path.read_text()) if self.path.exists() else {}
        self.message="DHCP disabled"
        self.active={}
        self.last_check=0
        self.lease_cache=[]
        self.lease_checked=0
    def interface(self,name):
        if not isinstance(name,str) or not NAME.fullmatch(name):raise ValueError("Invalid interface")
        p=self.engine.state["committed"].get(name)
        if not p:raise ValueError("Interface not confirmed")
        cfg=p["config"]
        if self.engine.desired.get(name)!=cfg or cfg["role"] not in ("LAN","DMZ"):raise ValueError("Interface must be saved LAN/DMZ")
        self.engine.verify(cfg)
        # Ensure live IPv4 identity is exact, with no secondary address or bridge membership.
        link=self.engine.backend.identity(cfg)
        if link.get("master") or len(link.get("addr_info",[]))!=1:raise ValueError("DHCP requires a single isolated IPv4 address")
        return cfg
    def check(self,pools):
        if len(pools)>MAX_POOLS:raise ValueError("Too many pools")
        nets=[]
        for name,p in pools.items():
            cfg=self.interface(name)
            net=ip.IPv4Interface(cfg["address"]).network
            if any(net.overlaps(x) for x in nets):raise ValueError("Overlapping DHCP subnets")
            nets.append(net)
            if cfg!=p["identity"]:raise ValueError("DHCP interface identity changed")
            normalized=normalize({"action":"dhcp-save","name":name,"start":p["start"],"end":p["end"],"lease":p["lease"],"dns":p["dns"]},cfg,p)
            if normalized!=p or len(p["reservations"])>MAX_RESERVATIONS:raise ValueError("Invalid saved pool")
    def restart(self,pools):
        self.runner.stop();self.active={}
        self.lease_cache=[];self.lease_checked=0
        if not pools:return
        self.check(pools)
        config=render(pools,self.runner.leasefile,self.routers)
        self.runner.validate(config)
        self.runner.start(config)
        self.active=pools.copy()
    def boot(self):
        try:
            self.restart(self.pools)
            self.message="Saved DHCP configuration started" if self.pools else "DHCP disabled"
        except Exception:
            self.runner.stop();self.active={}
            self.message="DHCP stopped: saved interface or Kea validation failed; retry after correction"
    def tick(self):
        if not self.active or time.monotonic()-self.last_check<2:return
        self.last_check=time.monotonic()
        try:
            if self.runner.leasefile.exists() and self.runner.leasefile.stat().st_size>16*1024*1024:raise ValueError("Lease storage limit exceeded")
            self.check(self.active)
            if not self.runner.running():raise ValueError("Kea process stopped")
        except Exception:
            self.runner.stop();self.active={}
            self.message="DHCP stopped: interface changed or Kea exited"
    def change(self,req):
        if self.engine.state["pending"]:raise ValueError("Finish interface trial before DHCP changes")
        op=req.get("action")
        if op=="dhcp-retry":
            if set(req)!={"action"}:raise ValueError("Invalid retry")
            self.boot();return
        name=req.get("name")
        if not isinstance(name,str) or not NAME.fullmatch(name):raise ValueError("Invalid interface")
        if op=="dhcp-router":
            if set(req)!={"action","name","enabled"} or type(req["enabled"])!=bool or name not in self.pools:raise ValueError("Invalid router option request")
            old=self.routers
            new={k:v for k,v in old.items() if k!=name}
            if req["enabled"]:
                cfg=self.interface(name)
                if cfg!=self.pools[name]["identity"]:raise ValueError("Pool identity changed")
                new[name]=cfg.copy()
            self.routers=new
            try:
                self.restart(self.pools)
                self.atomic(self.router_path,new)
            except Exception:
                self.routers=old
                try:self.restart(self.pools)
                except Exception:self.runner.stop();self.active={}
                raise
            self.message="DHCP router option saved; client leases must renew"
            return
        # Copy to keep the previous state intact if activation fails.
        new=json.loads(json.dumps(self.pools))
        if op=="dhcp-save":
            cfg=self.interface(name)
            new[name]=normalize(req,cfg,new.get(name))
        elif op=="dhcp-remove":
            if set(req)!={"action","name"} or name not in new:raise ValueError("Unknown pool")
            del new[name]
        elif op in ("dhcp-reserve","dhcp-unreserve"):
            expected={"action","name","mac","address"} if op=="dhcp-reserve" else {"action","name","mac"}
            if set(req)!=expected or name not in new:raise ValueError("Invalid reservation request")
            p=new[name];mac=req["mac"]
            if op=="dhcp-reserve":
                if mac not in p["reservations"] and len(p["reservations"])>=MAX_RESERVATIONS:raise ValueError("Too many reservations")
                a=reservation(p,mac,req["address"])
                if any(r["address"]==a and r["mac"].lower()!=mac for r in leases(self.runner.leasefile,self.pools)):
                    raise ValueError("Address has another unexpired lease")
                p["reservations"][mac]=a
            else:
                if mac not in p["reservations"]:raise ValueError("Unknown reservation")
                del p["reservations"][mac]
        else:raise ValueError("Unknown DHCP action")
        self.check(new)
        if new:self.runner.validate(render(new,self.runner.leasefile,self.routers))
        old=self.pools
        if op=="dhcp-remove" and name in self.routers:
            next_routers={k:v for k,v in self.routers.items() if k!=name}
            self.atomic(self.router_path,next_routers)
            self.routers=next_routers
        try:
            self.restart(new)
            self.atomic(self.path,new)
        except Exception:
            try:self.restart(old)
            except Exception:self.runner.stop();self.active={}
            self.message="DHCP change failed; previous configuration retained"
            raise
        self.pools=new
        self.message="DHCP configuration saved" if new else "DHCP disabled"
    def status(self):
        if not self.active:self.lease_cache=[]
        elif time.monotonic()-self.lease_checked>=5:
            self.lease_checked=time.monotonic()
            try:self.lease_cache=leases(self.runner.leasefile,self.active)
            except (OSError,ValueError,csv.Error):self.lease_cache=[]
        return {"routers":[name for name,p in self.pools.items() if self.routers.get(name)==p["identity"]],"pools":list(self.pools.values()),"active":sorted(self.active),"running":self.runner.running(),"message":self.message,"leases":self.lease_cache}
