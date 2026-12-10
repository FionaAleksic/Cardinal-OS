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
            if str(x.get("table"))=="4223":continue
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

"""Dedicated IPv4 transit routing, independent of appliance-originated traffic."""
import ipaddress as ip
import json
import re
import time
from pathlib import Path

TABLE="4223"
WAN_PROTO="243"
PRIOS=(12000,12001,12002)
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")

def normalize_wan(req,interfaces):
    if set(req)!={"action","lan","wan","gateway"} or req["action"]!="wan-save":raise ValueError("Invalid WAN request")
    a,b=req["lan"],req["wan"]
    if not isinstance(a,str) or not isinstance(b,str) or a==b or a not in interfaces or b not in interfaces or not NAME.fullmatch(a) or not NAME.fullmatch(b):raise ValueError("Select distinct confirmed interfaces")
    lan,wan=interfaces[a],interfaces[b]
    if lan["role"] not in ("LAN","DMZ") or wan["role"]!="WAN":raise ValueError("Select LAN/DMZ and WAN roles")
    gw=ip.IPv4Address(req["gateway"]);addr=ip.IPv4Interface(wan["address"])
    if not addr.network.network_address<gw<addr.network.broadcast_address or gw==addr.ip:raise ValueError("Gateway must be on WAN subnet")
    return {"lan":lan.copy(),"wan":wan.copy(),"gateway":str(gw)}

class LinuxWAN:
    def __init__(self,command):self.command=command
    def rules(self):return json.loads(self.command("ip","-j","-N","-4","rule","show"))
    def routes(self):
        return [r for r in json.loads(self.command("ip","-j","-N","-4","route","show","table","all")) if str(r.get("table"))==TABLE]
    def specs(self,c):
        lan=c["lan"]["name"]
        return [("priority",str(PRIOS[0]),"iif",lan,"lookup","main","suppress_prefixlength","0","protocol",WAN_PROTO),
                ("priority",str(PRIOS[1]),"iif",lan,"lookup",TABLE,"protocol",WAN_PROTO),
                ("priority",str(PRIOS[2]),"iif",lan,"prohibit","protocol",WAN_PROTO)]
    def rule_matches(self,r,c,i):
        if r.get("priority")!=PRIOS[i] or r.get("iif")!=c["lan"]["name"] or r.get("src","all") not in ("all","0.0.0.0/0") or r.get("dst","all") not in ("all","0.0.0.0/0"):return False
        if set(r)-{"priority","src","dst","iif","table","suppress_prefixlen","action","protocol","flags"}:return False
        if r.get("flags") or str(r.get("protocol"))!=WAN_PROTO:return False
        if i==0:return str(r.get("table")) in ("254","main") and r.get("suppress_prefixlen")==0
        if i==1:return str(r.get("table"))==TABLE and "suppress_prefixlen" not in r
        return r.get("action") in ("prohibit",8,"8")
    def route_matches(self,r,c,i):
        w=c["wan"];net=str(ip.IPv4Interface(w["address"]).network)
        if r.get("dev")!=w["name"] or str(r.get("protocol"))!=WAN_PROTO or r.get("nexthops") or r.get("metric",0)!=0 or r.get("flags") or str(r.get("type","unicast")) not in ("unicast","1"):return False
        if i==0:return r.get("dst")==net and not r.get("gateway") and str(r.get("scope")) in ("link","253")
        return r.get("dst","default") in ("default","0.0.0.0/0") and r.get("gateway")==c["gateway"]
    def route_specs(self,c):
        w=c["wan"];net=str(ip.IPv4Interface(w["address"]).network)
        return [("table",TABLE,net,"dev",w["name"],"scope","link","proto",WAN_PROTO),
                ("table",TABLE,"default","via",c["gateway"],"dev",w["name"],"proto",WAN_PROTO)]
    def check(self,c,complete=False):
        rules=self.rules();routes=self.routes()
        for r in rules:
            p=r.get("priority")
            if p in PRIOS:
                if not self.rule_matches(r,c,PRIOS.index(p)):raise ValueError("Reserved WAN rule priority occupied")
            elif p not in (0,32766,32767) or str(r.get("table")) not in ({"0":"255","32766":"254","32767":"253"}.get(str(p),""),{"0":"local","32766":"main","32767":"default"}.get(str(p),"")) or set(r)-{"priority","src","dst","table","protocol","flags"} or r.get("flags") or r.get("src","all") not in ("all","0.0.0.0/0") or r.get("dst","all") not in ("all","0.0.0.0/0"):
                raise ValueError("Foreign policy routing rules present")
        if any(sum(r.get("priority")==p for r in rules)!=1 for p in (0,32766,32767)):raise ValueError("Unexpected system routing rules")
        for r in routes:
            if not any(self.route_matches(r,c,i) for i in range(2)):raise ValueError("Reserved WAN table occupied")
        if complete:
            if any(sum(self.rule_matches(r,c,i) for r in rules)!=1 for i in range(3)) or any(sum(self.route_matches(r,c,i) for r in routes)!=1 for i in range(2)):
                raise ValueError("WAN routing state incomplete")
    def install(self,c):
        self.check(c)
        # Install terminal prohibit first so an incomplete table never falls back to main default.
        for i in (2,1,0):
            if not any(self.rule_matches(r,c,i) for r in self.rules()):
                self.command("ip","-4","rule","add",*self.specs(c)[i])
        for i,s in enumerate(self.route_specs(c)):
            if not any(self.route_matches(r,c,i) for r in self.routes()):self.command("ip","-4","route","add",*s)
        self.check(c,True)
    def remove(self,c):
        for i,s in enumerate(self.specs(c)):
            if any(self.rule_matches(r,c,i) for r in self.rules()):self.command("ip","-4","rule","del",*s)
        for i,s in reversed(list(enumerate(self.route_specs(c)))):
            if any(self.route_matches(r,c,i) for r in self.routes()):self.command("ip","-4","route","del",*s)
    def reverse_path_ok(self,c):
        # No global sysctl changes. Strict reverse-path filtering may reject WAN replies
        # while management still owns main default.
        base=Path("/proc/sys/net/ipv4/conf")
        return max(int((base/n/"rp_filter").read_text()) for n in ("all",c["wan"]["name"]))!=1

class WAN:
    def __init__(self,engine,atomic,backend):
        self.engine=engine;self.atomic=atomic;self.backend=backend
        self.path=engine.persistent/"wan-policy.json"
        self.saved=json.loads(self.path.read_text()) if self.path.exists() else None
        self.active=False;self.message="No WAN policy configured";self.last=0
    def interfaces(self):
        return {k:p["config"] for k,p in self.engine.state["committed"].items() if self.engine.desired.get(k)==p["config"]}
    def validate(self,c):
        if normalize_wan({"action":"wan-save","lan":c["lan"]["name"],"wan":c["wan"]["name"],"gateway":c["gateway"]},self.interfaces())!=c:raise ValueError("WAN identity changed")
        if self.engine.state["pending"] or not self.engine.backend.management_ready():raise ValueError("Management not ready or interface trial active")
        for k in ("lan","wan"):self.engine.verify(c[k])
        if not self.backend.reverse_path_ok(c):raise ValueError("Strict WAN rp_filter conflicts with separate default; configure loose mode locally")
    def boot(self):
        if not self.saved:return
        try:
            self.validate(self.saved);self.backend.install(self.saved);self.active=True;self.message="WAN policy active"
        except Exception as exc:self.active=False;self.message=str(exc)[:160]
    def health(self):
        if self.saved:
            if not self.active:raise ValueError("Saved WAN policy inactive")
            self.validate(self.saved);self.backend.check(self.saved,True)
    def tick(self):
        if not self.saved or time.monotonic()-self.last<2:return
        self.last=time.monotonic()
        try:self.health()
        except Exception as exc:self.active=False;self.message=str(exc)[:160]
    def change(self,req):
        op=req.get("action")
        if self.engine.state["pending"]:raise ValueError("Finish interface trial first")
        if op=="wan-save":
            if self.saved:raise ValueError("Remove previous WAN policy before changing")
            c=normalize_wan(req,self.interfaces());self.validate(c);self.backend.check(c)
            self.atomic(self.path,c);self.saved=c
            self.boot()
            if not self.active:raise ValueError(self.message)
        elif op=="wan-retry":
            if set(req)!={"action"} or not self.saved:raise ValueError("No saved WAN policy")
            self.boot()
            if not self.active:raise ValueError(self.message)
        elif op=="wan-remove":
            if set(req)!={"action"} or not self.saved:raise ValueError("No saved WAN policy")
            self.backend.remove(self.saved);self.atomic(self.path,None);self.saved=None;self.active=False;self.message="WAN policy removed"
        else:raise ValueError("Unknown WAN action")
    def depends(self,name):return bool(self.saved and any(self.saved[k]["name"]==name for k in ("lan","wan")))
    def stop(self):
        if self.saved:
            try:self.backend.remove(self.saved)
            except Exception as exc:print("WAN cleanup failed: "+str(exc)[:160],flush=True)
        self.active=False
    def status(self):return {"saved":self.saved,"active":self.active,"message":self.message,"table":int(TABLE)}


# WAN diagnostics: dhcpcd test mode receives offers without configuring a lease.
def parse_offer(raw):
    keys={"new_ip_address","new_subnet_cidr","new_subnet_mask","new_routers","new_domain_name_servers","new_dhcp_lease_time","new_dhcp_server_identifier"}
    found={}
    for line in raw.splitlines():
        k,sep,v=line.strip().partition("=")
        if sep and k in keys:
            if k in found:raise ValueError("Duplicate DHCP offer field")
            found[k]=v.strip("'\"").strip()
    a=ip.IPv4Address(found["new_ip_address"])
    prefix=found.get("new_subnet_cidr",found.get("new_subnet_mask"))
    net=ip.IPv4Interface(f"{a}/{prefix}")
    if a.is_unspecified or a.is_multicast or a.is_loopback or a.is_link_local or a.is_reserved or not net.network.network_address<a<net.network.broadcast_address:raise ValueError("Invalid offered address")
    def addresses(k):
        values=found.get(k,"").split()
        if len(values)>8:raise ValueError("Too many offered addresses")
        out=[]
        for v in values:
            addr=ip.IPv4Address(v)
            if addr.is_unspecified or addr.is_multicast or addr.is_loopback or addr.is_reserved:raise ValueError("Invalid offered option")
            out.append(str(addr))
        return out
    lease=int(found["new_dhcp_lease_time"]) if "new_dhcp_lease_time" in found else None
    if lease is not None and not 1<=lease<=4294967295:raise ValueError("Invalid offered lifetime")
    return {"address":str(net),"routers":addresses("new_routers"),"dns":addresses("new_domain_name_servers"),"server":addresses("new_dhcp_server_identifier"),"lease":lease}

class WANDiagnostics:
    def __init__(self,wan,root,runner=None,clock=time.monotonic):
        self.wan=wan;self.root=root;self.clock=clock
        self.runner=runner or self.launch
        self.proc=None;self.file=None;self.deadline=0;self.kind=None;self.identity=None
        self.result=None;self.message="No WAN diagnostic performed";self.last=-60
    def launch(self,args,output):
        return subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
    def start(self,req):
        op=req.get("action")
        if op not in ("wan-probe","wan-discover") or set(req)!={"action"}:raise ValueError("Invalid diagnostic request")
        if self.proc is not None:raise ValueError("Diagnostic already running")
        if self.clock()-self.last<10:raise ValueError("Wait 10 seconds between diagnostics")
        c=self.wan.saved
        if not c:raise ValueError("Save static WAN policy first")
        self.wan.health()
        self.identity=json.loads(json.dumps(c))
        w=c["wan"];name=w["name"]
        if not NAME.fullmatch(name):raise ValueError("Invalid interface")
        if op=="wan-probe":
            args=["ping","-4","-n","-I",name,"-c","2","-W","2",c["gateway"]]
            timeout=8
        else:
            # Empty config, explicit NIC, no system hooks except the packaged TEST
            # output hook. TEST never requests/installs a lease.
            args=["/usr/sbin/dhcpcd","-4","-T","-B","-L","-f","/dev/null","-t","12","-o","subnet_mask","-o","routers","-o","domain_name_servers","-o","dhcp_lease_time","-o","dhcp_server_identifier",name]
            timeout=18
        import tempfile
        self.file=tempfile.TemporaryFile(dir=self.root)
        try:self.proc=self.runner(args,self.file)
        except Exception:self.file.close();self.file=None;raise
        self.kind=op;self.deadline=self.clock()+timeout;self.last=self.clock()
        self.result=None;self.message="Diagnostic running"
    def stop(self,message="Diagnostic cancelled"):
        if self.proc is not None:
            if self.proc.poll() is None:
                if isinstance(self.proc,subprocess.Popen) and self.runner==self.launch:
                    import os,signal
                    try:os.killpg(self.proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                else:self.proc.kill()
                self.proc.wait(timeout=3)
            self.proc=None
        if self.file is not None:self.file.close();self.file=None
        self.message=message
    def tick(self):
        if self.proc is None:return
        try:
            if self.wan.saved!=self.identity:raise ValueError("WAN configuration changed")
            if self.file.seek(0,2)>65536:raise ValueError("Diagnostic output exceeds limit")
            self.wan.health()
            rc=self.proc.poll()
            if rc is None:
                if self.clock()>=self.deadline:self.stop("Diagnostic timed out")
                return
            self.file.seek(0)
            raw=self.file.read(65537)
            if len(raw)>65536:raise ValueError("Diagnostic output exceeds limit")
            if self.kind=="wan-probe":
                self.result={"gateway":self.identity["gateway"],"reachable":rc==0}
                self.stop("Gateway responded" if rc==0 else "No ICMP reply from gateway")
            elif rc==0:
                self.result=parse_offer(raw.decode("utf-8",errors="replace"))
                self.stop("DHCP offer received; not applied")
            else:self.stop("No DHCP offer received")
        except Exception as exc:self.stop("Diagnostic stopped: "+str(exc)[:120])
    def status(self):
        return {"running":self.proc is not None,"kind":self.kind,"result":self.result,"message":self.message,"identity":self.identity}
