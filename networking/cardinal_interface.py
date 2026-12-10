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
PERSIST=Path("/var/lib/cardinal-interface")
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
        if os.name!="nt":
            d=os.open(path.parent,os.O_RDONLY)
            try:os.fsync(d)
            finally:os.close(d)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def command(*args):
    return subprocess.check_output(args,text=True,timeout=4,stderr=subprocess.PIPE)

def request_config(req):
    base={"action","name","mac","role","address","mtu"}
    vlan=req.get("action")=="vlan"
    if set(req)!=(base|{"parent","vlan_id"} if vlan else base) or req.get("action") not in ("apply","vlan"):raise ValueError("Invalid request fields")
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
    cfg={"name":name,"mac":mac,"role":role,"address":str(addr),"mtu":mtu}
    if vlan:
        parent,vid=req["parent"],req["vlan_id"]
        if not isinstance(parent,str) or not NAME.fullmatch(parent) or parent=="lo" or type(vid)!=int or not 1<=vid<=4094 or name!=f"cvlan{vid}":
            raise ValueError("Invalid VLAN parent, name or ID")
        cfg.update(parent=parent,vlan_id=vid)
    return cfg

class Linux:
    def links(self):
        return json.loads(command("ip","-j","-d","address","show"))
    def routes(self):
        return json.loads(command("ip","-j","-4","route","show","table","all"))
    def management(self):
        cfg=json.loads(MGMT.read_text())
        name,mac=cfg["interface"],cfg["mac"]
        if not NAME.fullmatch(name) or not MAC.fullmatch(mac):raise ValueError("Invalid management identity")
        if not any(x.get("ifname")==name and x.get("address")==mac for x in self.links()):
            raise ValueError("Management NIC identity unavailable")
        return name,mac
    def physical(self,link):
        return (Path("/sys/class/net")/link["ifname"]/"device").exists()
    def parent(self,cfg):
        return self.identity({"name":cfg["parent"],"mac":cfg["mac"]})
    def identity(self,cfg):
        mgmt,mac=self.management()
        if cfg["name"]==mgmt or cfg["mac"]==mac:raise ValueError("Management interface is protected")
        links=self.links()
        matches=[x for x in links if x.get("ifname")==cfg["name"] and x.get("address")==cfg["mac"]]
        if "vlan_id" in cfg:
            parent=self.parent(cfg)
            if len(matches)!=1:raise ValueError("VLAN missing or identity changed")
            link=matches[0]
            info=link.get("linkinfo",{})
            if info.get("info_kind")!="vlan" or info.get("info_data",{}).get("id")!=cfg["vlan_id"] or not (link.get("link_index")==parent.get("ifindex") if "link_index" in link else link.get("link")==cfg["parent"]) or link.get("ifalias")!="cardinal-managed-vlan" or link.get("master"):
                raise ValueError("VLAN ownership or parent mismatch")
            return link
        if len(matches)!=1 or sum(x.get("address")==cfg["mac"] and self.physical(x) for x in links)!=1:
            raise ValueError("NIC missing, duplicated, or MAC changed")
        link=matches[0]
        if link.get("link_type")!="ether" or not self.physical(link) or link.get("master"):
            raise ValueError("Only independent physical or VM Ethernet NICs are supported")
        return link
    def management_ready(self):
        mgmt,_=self.management()
        return any(x.get("ifname")==mgmt and any(a.get("family")=="inet" and a.get("scope")=="global" for a in x.get("addr_info",[])) for x in self.links())
    def snapshot(self,cfg):
        if not self.management_ready():
            raise ValueError("Management IPv4 not ready; retry saved interfaces later")
        if "vlan_id" in cfg:
            parent=self.parent(cfg)
            if "UP" not in parent.get("flags",[]) or cfg["mtu"]>parent["mtu"]:raise ValueError("Parent must be up and MTU sufficient")
            if any(x.get("ifname")==cfg["name"] for x in self.links()):raise ValueError("VLAN name already exists")
            link={"flags":[],"addr_info":[],"mtu":cfg["mtu"]}
        else:link=self.identity(cfg)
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
        n=cfg["name"]
        if "vlan_id" in cfg:
            self.parent(cfg)
            command("ip","link","add","link",cfg["parent"],"name",n,"type","vlan","id",str(cfg["vlan_id"]))
            command("ip","link","set","dev",n,"alias","cardinal-managed-vlan")
            self.identity(cfg)
            ipv6=(Path("/proc/sys/net/ipv6/conf")/n/"disable_ipv6")
            self.ipv6(cfg,"1" if ipv6.exists() else None)
        else:
            self.identity(cfg)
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
        if "vlan_id" in cfg and not any(x.get("ifname")==cfg["name"] for x in self.links()):
            return
        link=self.identity(cfg)
        n=cfg["name"]
        # Never flush addresses or routes; refuse if another manager has claimed the NIC.
        if any(a.get("family")!="inet" or f'{a["local"]}/{a["prefixlen"]}'!=cfg["address"] for a in link.get("addr_info",[])):
            raise ValueError("Foreign address detected; local recovery required")
        if any(r.get("dev")==n and r.get("protocol")!="kernel" for r in self.routes()):
            raise ValueError("Foreign route detected; local recovery required")
        if "vlan_id" in cfg:
            command("ip","link","delete","dev",n)
            return
        if link.get("ifindex") is not None and any((x.get("link_index")==link.get("ifindex") or x.get("link")==n) and x.get("ifindex")!=link.get("ifindex") for x in self.links()):
            raise ValueError("Dependent link exists; remove it first")
        if self.has_address(link,cfg):command("ip","address","del",cfg["address"],"dev",n)
        command("ip","link","set","dev",n,"down")
        command("ip","link","set","dev",n,"mtu",str(snapshot["mtu"]))
        self.ipv6(cfg,snapshot["ipv6"])
    def inventory(self):
        management=self.management()
        return [{"name":x["ifname"],"mac":x.get("address",""),"mtu":x.get("mtu"),"up":"UP" in x.get("flags",[]),"carrier":"LOWER_UP" in x.get("flags",[]),"protected":x["ifname"]==management[0] or x.get("address")==management[1],"physical":(Path("/sys/class/net")/x["ifname"]/"device").exists(),"addresses":[f'{a["local"]}/{a["prefixlen"]}' for a in x.get("addr_info",[]) if a.get("family") in ("inet","inet6")]} for x in self.links() if x.get("link_type")=="ether" and NAME.fullmatch(x["ifname"])]

class Engine:
    def __init__(self,root,backend,clock=time.monotonic,persistent=None):
        self.root=root;self.backend=backend;self.clock=clock
        self.path=root/"journal.json"
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {"pending":None,"committed":{}}
        self.message="Ready"
        self.persistent=persistent
        self.desired_path=persistent/"desired.json" if persistent else None
        self.desired=json.loads(self.desired_path.read_text()) if self.desired_path and self.desired_path.exists() else {}
        self.port_path=persistent/"ports.json" if persistent else None
        self.ports=json.loads(self.port_path.read_text()) if self.port_path and self.port_path.exists() else {}
    def persist(self):
        if self.desired_path:atomic(self.desired_path,self.desired)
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
        # A committed persistent intent may exist if a crash happened between
        # the two atomic writes. Adopt it only if the actual link verifies.
        p=self.state["pending"]
        if p:
            cfg=p["config"]
            if self.desired.get(cfg["name"])==cfg:
                try:
                    self.verify(cfg)
                    self.state["committed"][cfg["name"]]=p
                    self.state["pending"]=None;self.save()
                except Exception:self.rollback()
            else:self.rollback()
        if not self.persistent:return
        # Complete interrupted release before attempting boot replay.
        for name,p in list(self.state["committed"].items()):
            if name not in self.desired:
                self.backend.restore(p["config"],p["snapshot"])
                del self.state["committed"][name];self.save()
        failures=[]
        for name,cfg in sorted(self.desired.items(),key=lambda item:("vlan_id" in item[1],item[0])):
            if name in self.state["committed"]:continue
            try:
                cfg=request_config({"action":"vlan" if "vlan_id" in cfg else "apply",**cfg})
                if "vlan_id" in cfg:self.check_parent(cfg)
                snap=self.backend.snapshot(cfg)
                self.state["pending"]={"config":cfg,"snapshot":snap,"deadline":self.clock()+TIMEOUT}
                self.save()
                self.backend.apply(cfg,snap)
                self.verify(cfg)
                self.state["committed"][name]=self.state["pending"]
                self.state["pending"]=None;self.save()
            except Exception:
                failures.append(name)
                if self.state["pending"]:
                    try:self.rollback()
                    except Exception:raise ValueError("Boot recovery requires local console")
        self.message="Saved interfaces restored" if not failures else "Saved interfaces not restored: "+", ".join(failures)
    def verify(self,cfg):
        link=self.backend.identity(cfg)
        if "UP" not in link.get("flags",[]) or link.get("mtu")!=cfg["mtu"] or not Linux.has_address(link,cfg):
            raise ValueError("Trial no longer matches live settings")
    def check_parent(self,cfg):
        p=self.state["committed"].get(cfg["parent"])
        if not p or "vlan_id" in p["config"] or p["config"]["mac"]!=cfg["mac"]:
            raise ValueError("VLAN parent must be a confirmed CARDINAL Ethernet port")
        self.verify(p["config"])
    def tick(self):
        p=self.state["pending"]
        if p and self.clock()>=p["deadline"]:self.rollback()
    def act(self,req):
        self.tick()
        op=req.get("action")
        if op in ("apply","vlan"):
            if self.state["pending"]:raise ValueError("Confirm or roll back the current trial first")
            cfg=request_config(req)
            if "vlan_id" in cfg:self.check_parent(cfg)
            if cfg["name"] in self.desired:raise ValueError("Saved interface exists; release it before changing")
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
                p=self.state["pending"];self.verify(p["config"])
                if self.persistent:
                    name=p["config"]["name"]
                    self.desired[name]=p["config"]
                    try:self.persist()
                    except Exception:
                        del self.desired[name];raise
                self.state["committed"][p["config"]["name"]]=p
                self.state["pending"]=None;self.save()
                self.message="Confirmed and saved" if self.persistent else "Confirmed until reboot"
        elif op=="release":
            if set(req)!={"action","name"} or self.state["pending"]:raise ValueError("Invalid release")
            name=req["name"]
            if any(c.get("parent")==name for c in self.desired.values()) or any(p["config"].get("parent")==name for p in self.state["committed"].values()):raise ValueError("Remove dependent VLANs first")
            if name not in self.state["committed"] and name not in self.desired:raise ValueError("Port not managed")
            p=self.state["committed"].get(name)
            if name in self.desired:
                old=self.desired.pop(name)
                try:self.persist()
                except Exception:self.desired[name]=old;raise
            if p:
                self.backend.restore(p["config"],p["snapshot"])
                del self.state["committed"][name];self.save()
            self.message="Port released"
        elif op=="retry":
            if set(req)!={"action"} or self.state["pending"]:raise ValueError("Invalid retry")
            self.recover()
        else:raise ValueError("Unknown action")
    def publish(self):
        try: inventory=self.backend.inventory()
        except Exception:inventory=[]
        changed=False
        for item in sorted(inventory,key=lambda x:x["mac"]):
            if item["physical"] and MAC.fullmatch(item["mac"]) and item["mac"] not in self.ports:
                self.ports[item["mac"]]=max(self.ports.values(),default=0)+1;changed=True
        if changed and self.port_path:atomic(self.port_path,self.ports)
        for item in inventory:
            item["port"]=self.ports.get(item["mac"]) if item["physical"] else None
        p=self.state["pending"]
        atomic(self.root/"status.json",{"inventory":inventory,"pending":None if not p else {"config":p["config"],"seconds":max(0,int(p["deadline"]-self.clock()))},"committed":[p["config"] for p in self.state["committed"].values()],"saved":list(self.desired.values()),"persistent":bool(self.persistent),"message":self.message,"updated":time.time()},0o644)

        return inventory

def read_exact(conn,n):
    out=bytearray()
    while len(out)<n:
        b=conn.recv(n-len(out))
        if not b:raise ValueError("Incomplete request")
        out.extend(b)
    return bytes(out)

def main():
    import grp
    import sys
    sys.path.insert(0,"/usr/local/lib/cardinal")
    from cardinal_dhcp import DHCP
    from cardinal_routing import Routing,LinuxRoutes,WAN,LinuxWAN,WANDiagnostics,DynamicWAN,DynamicLinux,DynamicTransit
    from cardinal_firewall import Firewall,Nft,Zones
    from cardinal_nat import NAT
    from cardinal_dns import DNS
    import signal
    Nft().forward(False)
    engine=Engine(ROOT,Linux(),persistent=PERSIST)
    # Management DHCP may settle shortly after the bootstrap unit exits.
    if engine.desired and not engine.state["pending"]:
        for _ in range(20):
            try:
                if engine.backend.management_ready():break
            except (OSError,ValueError,KeyError,subprocess.SubprocessError):pass
            time.sleep(1)
    try:engine.recover()
    except Exception:engine.message="Pending recovery failed; local console required"
    dhcp=DHCP(engine,atomic)
    dhcp.boot()
    nat=NAT(engine,atomic)
    wan=WAN(engine,atomic,LinuxWAN(command))
    diagnostics=WANDiagnostics(wan,ROOT)
    dynamic=DynamicWAN(engine,atomic,DynamicLinux(engine,command))
    uplink=DynamicTransit(engine,atomic,dynamic,LinuxWAN(command),Nft())
    dns=DNS(engine,atomic,uplink,dynamic)
    def before_lease_change():
        try:dns.stop();dns.stop_probe()
        finally:uplink.stop()
    dynamic.before_change=before_lease_change
    firewall=Firewall(engine,atomic,nat=nat,wan=wan)
    zones=Zones(engine,atomic,dynamic)
    routing=Routing(engine,atomic,LinuxRoutes(command),forwarding_allowed=lambda:firewall.active or uplink.active)
    stopping=False
    def stop_signal(*_):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop_signal)
    signal.signal(signal.SIGINT,stop_signal)
    try:
        routing.boot()
        wan.boot()
        if dynamic.saved or dynamic.record or uplink.saved or uplink.record:
            if firewall.saved['enabled']:
                firewall.saved['enabled']=False
                atomic(firewall.path,firewall.saved)
            dynamic.boot()
        firewall.boot()
        if uplink.saved:uplink.tick()
        serve(engine,dhcp,routing,firewall,nat,wan,diagnostics,dynamic,uplink,dns,zones,grp,lambda:stopping)
    finally:
        try:
            try:dns.stop();dns.stop_probe()
            finally:firewall.stop()
        finally:
            try:dynamic.cleanup()
            except Exception as exc:print("Dynamic WAN cleanup failed: "+str(exc)[:160],flush=True)
            diagnostics.stop()
            wan.stop()
            routing.stop()
            dhcp.runner.stop()

def serve(engine,dhcp,routing,firewall,nat,wan,diagnostics,dynamic,uplink,dns,zones,grp,stopping):
    try:
        from cardinal_sessions import SessionMonitor
        session_monitor=SessionMonitor()
    except ImportError:
        session_monitor=None  # Images without the optional module keep normal networking.
    path=ROOT/"control.sock";path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(str(path));os.chown(path,0,grp.getgrnam("cardinal-web").gr_gid);path.chmod(0o660)
        server.listen(4);server.settimeout(1)
        while not stopping():
            try:engine.tick()
            except Exception:engine.message="Automatic rollback failed; local console required"
            wan.tick()
            diagnostics.tick()
            dynamic.tick()
            if dynamic.saved or uplink.saved or uplink.record:uplink.tick()
            else:firewall.tick()
            dns.tick()
            dhcp.tick()
            routing.tick()
            inventory=engine.publish()
            atomic(ROOT/"dhcp-status.json",{"updated":time.time(),**dhcp.status()},0o644)
            atomic(ROOT/"routing-status.json",{"updated":time.time(),**routing.status()},0o644)
            atomic(ROOT/"firewall-status.json",{"updated":time.time(),**firewall.status(),"dynamic_uplink_active":uplink.active,"zones":zones.status()},0o644)
            atomic(ROOT/"nat-status.json",{"updated":time.time(),**nat.status(firewall)},0o644)
            atomic(ROOT/"wan-status.json",{"updated":time.time(),**wan.status(),"diagnostic":diagnostics.status(),"dynamic":dynamic.status(),"uplink":uplink.status(),"dns":dns.status()},0o644)
            try:conn,_=server.accept()
            except socket.timeout:continue
            with conn:
                conn.settimeout(2)
                try:
                    n=struct.unpack("!I",read_exact(conn,4))[0]
                    if not 1<=n<=4096:raise ValueError("Invalid request size")
                    req=json.loads(read_exact(conn,n))
                    if not isinstance(req,dict):raise ValueError("Invalid request")
                    maintenance=Path("/run/cardinal-update/network-maintenance").exists()
                    op=req.get("action")
                    if op=="sessions-list":
                        result=(session_monitor.reply(req,firewall.active or uplink.active,
                                                      firewall.interfaces(),inventory,maintenance)
                                if session_monitor else {"ok":False})
                        try:conn.sendall(json.dumps(result,separators=(",",":")).encode()+b"\n")
                        except OSError:pass
                        continue
                    if maintenance:raise ValueError("Firmware maintenance in progress")
                    if diagnostics.proc is not None and op!="fw-disable":raise ValueError("Finish the WAN diagnostic before changing network services")
                    if isinstance(op,str) and op.startswith("object-"):
                        if firewall.saved["enabled"] or firewall.active or uplink.saved or uplink.record or engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials before object changes")
                        if op=="object-rule-add":
                            if dynamic.saved or dynamic.record:raise ValueError("Remove dynamic WAN before static object rule expansion")
                            firewall.append_object_rules(req)
                            reply={"ok":True,"message":firewall.message}
                        else:
                            firewall.change_object(req)
                            reply={"ok":True,"message":"Policy object configuration saved"}
                    elif isinstance(op,str) and op.startswith("zone-"):
                        if firewall.saved["enabled"] or firewall.active or uplink.saved or uplink.record or engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials before zone changes")
                        if op=="zone-rule-add":
                            if dynamic.saved or dynamic.record:raise ValueError("Remove dynamic WAN before static zone rule expansion")
                            firewall.append_zone_rules(req,zones)
                            reply={"ok":True,"message":firewall.message}
                        else:
                            zones.change(req)
                            reply={"ok":True,"message":"Zone configuration saved; existing policies unchanged"}
                    elif isinstance(op,str) and op.startswith("dns-"):
                        dns.change(req)
                        reply={"ok":True,"message":dns.message}
                    elif isinstance(op,str) and op.startswith("uplink-"):
                        if firewall.saved["enabled"] or wan.saved or engine.state["pending"]:raise ValueError("Disable static forwarding and WAN policy first")
                        if op=="uplink-enable" and routing.saved:raise ValueError("Remove static routes before enabling dynamic uplink")
                        if op=="uplink-disable":
                            try:dns.stop();dns.stop_probe()
                            finally:uplink.change(req)
                        else:
                            if op=="uplink-retry":dns.stop();dns.stop_probe()
                            uplink.change(req)
                        reply={"ok":True,"message":uplink.message}
                    elif op=="fw-disable" and (uplink.saved or uplink.record):
                        try:dns.stop();dns.stop_probe()
                        finally:uplink.change({"action":"uplink-disable"})
                        reply={"ok":True,"message":uplink.message}
                    elif isinstance(op,str) and op.startswith("dynamic-"):
                        if op=="dynamic-remove" and dns.saved:raise ValueError("Disable DNS forwarding before removing WAN")
                        if op=="dynamic-remove" and (uplink.saved or uplink.record):raise ValueError("Disable dynamic uplink before removing port")
                        if firewall.saved["enabled"] or engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials first")
                        if op=="dynamic-save" and wan.saved:raise ValueError("Remove static WAN policy before dynamic WAN preview")
                        dynamic.change(req)
                        reply={"ok":True,"message":dynamic.message}
                    elif (dynamic.saved or dynamic.record or uplink.saved or uplink.record) and op!="fw-disable":
                        raise ValueError("Remove dynamic WAN preview before other network changes")
                    elif isinstance(op,str) and op.startswith("fw-"):
                        firewall.change(req)
                        reply={"ok":True,"message":firewall.message}
                    elif isinstance(op,str) and op.startswith("nat-"):
                        nat.change(req,firewall.saved)
                        reply={"ok":True,"message":"NAT draft saved; enable firewall to activate"}
                    elif op in ("wan-probe","wan-discover"):
                        if op=="wan-discover" and firewall.saved["enabled"]:raise ValueError("Disable forwarding before DHCP discovery")
                        diagnostics.start(req)
                        reply={"ok":True,"message":diagnostics.message}
                    elif firewall.active:
                        raise ValueError("Disable forwarding before changing network services")
                    elif isinstance(op,str) and op.startswith("wan-"):
                        if firewall.saved["enabled"]:raise ValueError("Disable saved forwarding before WAN changes")
                        wan.change(req)
                        reply={"ok":True,"message":wan.message}
                    elif isinstance(op,str) and op.startswith("dhcp-"):
                        dhcp.change(req)
                        reply={"ok":True,"message":dhcp.message}
                    elif isinstance(op,str) and op.startswith("route-"):
                        routing.change(req)
                        reply={"ok":True,"message":routing.message}
                    else:
                        if op=="release" and zones.depends(req.get("name")):raise ValueError("Remove custom zone membership before releasing interface")
                        if op=="release" and wan.depends(req.get("name")):raise ValueError("Remove WAN policy before releasing interface")
                        if op=="release" and nat.depends(req.get("name")):raise ValueError("Remove dependent NAT rules before releasing interface")
                        if op=="release" and firewall.depends(req.get("name")):raise ValueError("Remove dependent firewall rules before releasing interface")
                        if op=="release" and routing.depends(req.get("name")):raise ValueError("Remove dependent routes before releasing interface")
                        if op=="release" and req.get("name") in dhcp.pools:raise ValueError("Remove DHCP pool before releasing interface")
                        engine.act(req)
                        reply={"ok":True,"message":engine.message}
                except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as exc:
                    reply={"ok":False,"message":str(exc)[:240]}
                    engine.message=reply["message"]
                wan.tick()
                diagnostics.tick()
                dynamic.tick()
                if dynamic.saved or uplink.saved or uplink.record:uplink.tick()
                else:firewall.tick()
                dns.tick()
                dhcp.tick()
                routing.tick()
                engine.publish()
                atomic(ROOT/"dhcp-status.json",{"updated":time.time(),**dhcp.status()},0o644)
                atomic(ROOT/"routing-status.json",{"updated":time.time(),**routing.status()},0o644)
                atomic(ROOT/"firewall-status.json",{"updated":time.time(),**firewall.status(),"dynamic_uplink_active":uplink.active,"zones":zones.status()},0o644)
                atomic(ROOT/"nat-status.json",{"updated":time.time(),**nat.status(firewall)},0o644)
                atomic(ROOT/"wan-status.json",{"updated":time.time(),**wan.status(),"diagnostic":diagnostics.status(),"dynamic":dynamic.status(),"uplink":uplink.status(),"dns":dns.status()},0o644)
                try:conn.sendall(json.dumps(reply).encode()+b"\n")
                except OSError:pass

if __name__=="__main__":main()
