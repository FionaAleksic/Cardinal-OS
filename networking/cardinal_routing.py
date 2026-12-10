#!/usr/bin/env python3
"""Persistent, restricted host IPv4 routing; no forwarding or policy rules."""
import ipaddress as ip
import json
from pathlib import Path
import re
import subprocess
import time

PROTO="242"
DEFAULT_METRIC=42700
LIMIT=16
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
FORBIDDEN=tuple(ip.IPv4Network(x) for x in ("0.0.0.0/8","127.0.0.0/8","169.254.0.0/16","224.0.0.0/3"))

def normalize(req,cfg):
    if set(req)!={"action","name","destination","gateway","metric"} or req["action"]!="route-add":
        raise ValueError("Invalid route fields")
    if req["name"]!=cfg["name"] or not NAME.fullmatch(req["name"]):raise ValueError("Invalid interface")
    if not isinstance(req["destination"],str) or "/" not in req["destination"] or not isinstance(req["gateway"],str):
        raise ValueError("IPv4 destination/prefix and gateway required")
    dst=ip.IPv4Network(req["destination"],strict=True)
    gw=ip.IPv4Address(req["gateway"])
    local=ip.IPv4Interface(cfg["address"])
    if not local.network.network_address<gw<local.network.broadcast_address or gw==local.ip or any(gw in n for n in FORBIDDEN):
        raise ValueError("Gateway must be another usable address on selected interface")
    metric=req["metric"]
    if type(metric)!=int:raise ValueError("Metric must be integer")
    if dst.prefixlen==0:
        if cfg["role"]!="WAN" or metric!=DEFAULT_METRIC:raise ValueError("Default route requires WAN and fallback metric 42700")
    elif not 1<=metric<=4096 or any(dst.overlaps(n) for n in FORBIDDEN):
        raise ValueError("Invalid destination or metric (1-4096)")
    return {"destination":str(dst),"gateway":str(gw),"metric":metric,"identity":cfg.copy()}

def dest(row):
    return "0.0.0.0/0" if row.get("dst","default")=="default" else str(ip.IPv4Network(row["dst"],strict=False))

def exact(row,r):
    return (dest(row)==r["destination"] and row.get("gateway")==r["gateway"]
            and row.get("dev")==r["identity"]["name"] and row.get("metric",0)==r["metric"]
            and str(row.get("protocol"))==PROTO and str(row.get("table","main")) in ("254","main")
            and str(row.get("type","unicast")) in ("unicast","1") and not row.get("nexthops"))

class LinuxRoutes:
    def __init__(self,command):self.command=command
    def rows(self):return json.loads(self.command("ip","-j","-N","-4","route","show","table","all"))
    def forwarding_off(self):return Path("/proc/sys/net/ipv4/ip_forward").read_text().strip()=="0"
    def args(self,r):
        return ("table","main",r["destination"],"via",r["gateway"],"dev",r["identity"]["name"],"proto",PROTO,"metric",str(r["metric"]))
    def add(self,r):self.command("ip","-4","route","add",*self.args(r))
    def remove(self,r):self.command("ip","-4","route","del",*self.args(r))

class Routing:
    def __init__(self,engine,atomic,backend,forwarding_allowed=lambda:False):
        self.engine=engine;self.atomic=atomic;self.backend=backend;self.forwarding_allowed=forwarding_allowed
        self.path=engine.persistent/"routes.json"
        self.saved=json.loads(self.path.read_text()) if self.path.exists() else {}
        if not isinstance(self.saved,dict) or len(self.saved)>LIMIT:raise ValueError("Invalid route storage")
        self.message="Routing ready; forwarding controlled separately"
        self.last=0;self.active=[];self.errors={}
        self.observed=[];self.observed_at=0
    def interface(self,r):
        cfg=r["identity"]
        if self.engine.desired.get(cfg["name"])!=cfg or self.engine.state["committed"].get(cfg["name"],{}).get("config")!=cfg:
            raise ValueError("Route requires confirmed saved interface")
        self.engine.verify(cfg)
        if not self.engine.backend.management_ready():raise ValueError("Management IPv4 not ready")
        # Revalidate stored configuration on every replay.
        if normalize({"action":"route-add","name":cfg["name"],"destination":r["destination"],"gateway":r["gateway"],"metric":r["metric"]},cfg)!=r:
            raise ValueError("Invalid stored route")
    def check(self,r,rows,allow_owned):
        self.interface(r)
        if not self.backend.forwarding_off() and not self.forwarding_allowed():raise ValueError("Disable IPv4 forwarding before using this preview")
        net=ip.IPv4Network(r["destination"])
        for x in rows:
            other=ip.IPv4Network(dest(x))
            if allow_owned and exact(x,r):continue
            if net.prefixlen==0:
                if other.prefixlen==0 and str(x.get("table","main")) in ("254","main"):
                    if str(x.get("protocol"))==PROTO or int(x.get("metric",0))>=r["metric"]:
                        raise ValueError("Conflicting default route; management priority protected")
                continue
            if other.prefixlen and net.overlaps(other):raise ValueError("Destination overlaps existing route or connected network")
        if net.prefixlen:
            for x in self.engine.backend.links():
                for a in x.get("addr_info",[]):
                    if a.get("family")=="inet" and net.overlaps(ip.IPv4Interface(f'{a["local"]}/{a["prefixlen"]}').network):
                        raise ValueError("Destination overlaps a local interface")
    def owned(self,r,rows=None):
        rows=self.backend.rows() if rows is None else rows
        return any(exact(x,r) for x in rows)
    def remove_owned(self,r):
        if self.owned(r):
            self.backend.remove(r)
            if self.owned(r):raise ValueError("Owned route remains after removal")
    def activate(self,r,allow_owned=True):
        rows=self.backend.rows()
        self.check(r,rows,allow_owned)
        if not self.owned(r,rows):self.backend.add(r)
        if not self.owned(r):raise ValueError("Route verification failed")
    def save(self,new):
        self.atomic(self.path,new);self.saved=new
    def reconcile(self):
        active=[];errors={}
        for key,r in self.saved.items():
            try:
                if key!=r["destination"]:raise ValueError("Route key mismatch")
                self.activate(r)
                active.append(key)
            except Exception as exc:
                errors[key]=str(exc)[:160]
                # An exact previously recorded route may be removed; never flush.
                try:self.remove_owned(r)
                except Exception:errors[key]="Route cleanup failed; local console required"
        self.active=active;self.errors=errors
        self.message="Saved routes restored" if not errors else "Some routes inactive; see status"
    def boot(self):self.reconcile()
    def tick(self):
        if time.monotonic()-self.last<5:return
        self.last=time.monotonic()
        # Do not silently re-add routes removed by an administrator. Explicit Retry.
        active=[];errors={}
        if not self.saved:self.active=[];self.errors={};return
        for key,r in self.saved.items():
            try:
                rows=self.backend.rows()
                self.check(r,rows,True)
                if not self.owned(r,rows):raise ValueError("Route absent; retry to restore")
                active.append(key)
            except Exception as exc:
                errors[key]=str(exc)[:160]
                try:self.remove_owned(r)
                except Exception:errors[key]="Route cleanup failed; local console required"
        self.active=active;self.errors=errors
    def change(self,req):
        if self.engine.state["pending"]:raise ValueError("Finish interface trial before routing changes")
        op=req.get("action")
        if op=="route-retry":
            if set(req)!={"action"}:raise ValueError("Invalid retry")
            self.reconcile();return
        if op=="route-add":
            name=req.get("name")
            if not isinstance(name,str):raise ValueError("Invalid interface")
            cfg=self.engine.desired.get(name)
            if not cfg:raise ValueError("Select confirmed saved interface")
            r=normalize(req,cfg);key=r["destination"]
            if key in self.saved or len(self.saved)>=LIMIT:raise ValueError("Duplicate route or route limit reached")
            net=ip.IPv4Network(key)
            if net.prefixlen and any(ip.IPv4Network(k).prefixlen and net.overlaps(ip.IPv4Network(k)) for k in self.saved):
                raise ValueError("Overlapping saved static route")
            self.check(r,self.backend.rows(),False)
            # Write approved intent before changing kernel; boot replay is safe after interruption.
            old=self.saved.copy();self.save({**old,key:r})
            try:self.activate(r,False)
            except Exception:
                # No replace: a competing route may have appeared after validation.
                # Keep the saved intent only if the exact owned entry is present.
                if not self.owned(r):self.save(old)
                raise
            self.message="Route installed and saved"
        elif op=="route-remove":
            if set(req)!={"action","destination"} or not isinstance(req["destination"],str) or req["destination"] not in self.saved:raise ValueError("Unknown route")
            key=req["destination"];r=self.saved[key]
            self.remove_owned(r)
            self.save({k:v for k,v in self.saved.items() if k!=key})
            self.message="Route removed"
        else:raise ValueError("Unknown route action")
        self.last=0;self.tick()
    def depends(self,name):return any(r["identity"]["name"]==name for r in self.saved.values())
    def stop(self):
        # Cleanly remove only our routes before service replacement/rollback.
        for r in self.saved.values():
            try:self.remove_owned(r)
            except Exception as exc:
                print("Route cleanup failed: "+str(exc)[:160],flush=True)
    def status(self):
        if time.monotonic()-self.observed_at>=2:
            self.observed_at=time.monotonic()
            try:rows=self.backend.rows()
            except (OSError,ValueError,subprocess.SubprocessError):rows=[]
            self.observed=[{k:x[k] for k in ("dst","gateway","dev","metric","protocol","table","type") if k in x} for x in rows[:512]]
        return {"saved":list(self.saved.values()),"active":self.active,"errors":self.errors,"message":self.message,"observed":self.observed}
