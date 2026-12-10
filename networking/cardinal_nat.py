#!/usr/bin/env python3
"""NAT policy for confirmed static IPv4 data interfaces; no implicit allow."""
import ipaddress as ip
import json
import re
import secrets

LIMIT=32
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
ID=re.compile(r"[0-9a-f]{12}\Z")

def normalize(req,interfaces):
    mode=req.get("mode")
    common={"action","mode","lan","wan","network"}
    expected=common|({"protocol","external","target","internal"} if mode=="dnat" else set())
    if set(req)!=expected or req.get("action")!="nat-add" or mode not in ("masquerade","snat","dnat"):
        raise ValueError("Invalid NAT fields")
    lan,wan=req["lan"],req["wan"]
    if not isinstance(lan,str) or not isinstance(wan,str) or lan==wan or lan not in interfaces or wan not in interfaces or not NAME.fullmatch(lan) or not NAME.fullmatch(wan):
        raise ValueError("Select distinct confirmed LAN/DMZ and WAN interfaces")
    l,w=interfaces[lan],interfaces[wan]
    if l["role"] not in ("LAN","DMZ") or w["role"]!="WAN":raise ValueError("Invalid NAT roles")
    local=ip.IPv4Interface(l["address"]);outside=ip.IPv4Interface(w["address"])
    if not isinstance(req["network"],str) or "/" not in req["network"]:raise ValueError("IPv4 CIDR required")
    net=ip.IPv4Network(req["network"],strict=True)
    if mode!="dnat" and not net.subnet_of(local.network):raise ValueError("Source network must be inside LAN/DMZ subnet")
    result={"mode":mode,"lan":l.copy(),"wan":w.copy(),"network":str(net)}
    if mode=="dnat":
        proto=req["protocol"]
        if proto not in ("tcp","udp"):raise ValueError("TCP or UDP required")
        for k in ("external","internal"):
            if type(req[k])!=int or not 1<=req[k]<=65535:raise ValueError("Invalid port")
        if not isinstance(req["target"],str):raise ValueError("IPv4 target required")
        target=ip.IPv4Address(req["target"])
        if not local.network.network_address<target<local.network.broadcast_address or target==local.ip or target==outside.ip:
            raise ValueError("Target must be a non-router host on LAN/DMZ")
        result.update(protocol=proto,external=req["external"],target=str(target),internal=req["internal"])
    return result

def covers(rule,r):
    if rule.get("enabled",True) is not True or rule["verdict"]!="allow":return False
    a,b=rule["source"]["name"],rule["destination"]["name"]
    src,dst=ip.IPv4Network(rule["src"]),ip.IPv4Network(rule["dst"])
    if r["mode"]=="dnat":
        if (a,b)!=(r["wan"]["name"],r["lan"]["name"]) or not ip.IPv4Network(r["network"]).subnet_of(src) or ip.IPv4Address(r["target"]) not in dst:return False
        if rule["protocol"]=="any":return True
        if rule["protocol"]!=r["protocol"]:return False
        ports=[int(p) for p in rule["port"].split("-")]
        return ports[0]<=r["internal"]<=ports[-1]
    return (a,b)==(r["lan"]["name"],r["wan"]["name"]) and ip.IPv4Network(r["network"]).subnet_of(src)

def compile_nat(rules):
    pre=[];post=[];guard=[]
    for r in rules:
        a,b=r["lan"]["name"],r["wan"]["name"]
        if not NAME.fullmatch(a) or not NAME.fullmatch(b) or not ID.fullmatch(r["id"]):raise ValueError("Invalid NAT identity")
        wan=str(ip.IPv4Interface(r["wan"]["address"]).ip)
        net=str(ip.IPv4Network(r["network"],strict=True))
        comment=f'comment "cnat_{r["id"]}"'
        if r["mode"]=="dnat":
            proto=r["protocol"];ext=r["external"];target=r["target"];port=r["internal"]
            pre.append(f' iifname "{b}" meta iif @alive ip saddr {net} ip daddr {wan} {proto} dport {ext} counter dnat to {target}:{port} {comment}')
            # Never deliver a translated packet to the appliance itself, even
            # if its local addressing changes after validation.
            guard.append(f' iifname "{b}" ct status dnat ct original ip daddr {wan} ip daddr {target} {proto} dport {port} counter drop')
        else:
            expr=f' iifname "{a}" oifname "{b}" meta iif @alive meta oif @alive ip saddr {net} counter'
            post.append(expr+(" masquerade" if r["mode"]=="masquerade" else " snat to "+wan)+" "+comment)
    return [" chain nat_pre { type nat hook prerouting priority dstnat; policy accept;",*pre," }",
            " chain nat_post { type nat hook postrouting priority srcnat; policy accept;",*post," }",
            " chain nat_local_guard { type filter hook input priority -10; policy accept;",*guard," }"]

class NAT:
    def __init__(self,engine,atomic):
        self.engine=engine;self.atomic=atomic
        self.path=engine.persistent/"nat.json"
        self.rules=json.loads(self.path.read_text()) if self.path.exists() else []
        if not isinstance(self.rules,list) or len(self.rules)>LIMIT:raise ValueError("Invalid NAT storage")
    def interfaces(self):
        return {name:p["config"] for name,p in self.engine.state["committed"].items() if self.engine.desired.get(name)==p["config"]}
    def validate(self,policy):
        interfaces=self.interfaces();ids=set();keys=set()
        for r in self.rules:
            id=r["id"]
            if not isinstance(id,str) or not ID.fullmatch(id) or id in ids:raise ValueError("Invalid NAT ID")
            ids.add(id)
            req={"action":"nat-add","mode":r["mode"],"lan":r["lan"]["name"],"wan":r["wan"]["name"],"network":r["network"]}
            if r["mode"]=="dnat":req.update({k:r[k] for k in ("protocol","external","target","internal")})
            if {**normalize(req,interfaces),"id":id}!=r:raise ValueError("NAT interface identity changed")
            # At most one translation for a WAN port/protocol, or source pair.
            key=(r["wan"]["name"],r["protocol"],r["external"]) if r["mode"]=="dnat" else (r["lan"]["name"],r["wan"]["name"])
            if key in keys:raise ValueError("Conflicting NAT rule")
            keys.add(key)
            if r["mode"]=="dnat":
                if any(a.get("local")==r["target"] for link in self.engine.backend.links() for a in link.get("addr_info",[]) if a.get("family")=="inet"):
                    raise ValueError("DNAT target is a local appliance address")
            if policy["enabled"] and not any(covers(f,r) for f in policy["rules"]):
                raise ValueError("NAT requires a matching explicit firewall allow rule")
        return self.rules if policy["enabled"] else []
    def change(self,req,policy):
        if policy["enabled"] or self.engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials before NAT changes")
        old=self.rules
        if req.get("action")=="nat-add":
            if len(old)>=LIMIT:raise ValueError("NAT rule limit reached")
            self.rules=old+[{**normalize(req,self.interfaces()),"id":secrets.token_hex(6)}]
        elif req.get("action")=="nat-remove":
            if set(req)!={"action","id"} or not any(r["id"]==req["id"] for r in old):raise ValueError("Unknown NAT rule")
            self.rules=[r for r in old if r["id"]!=req["id"]]
        else:raise ValueError("Unknown NAT action")
        try:
            if req["action"]=="nat-add":self.validate(policy)
            self.atomic(self.path,self.rules)
        except Exception:self.rules=old;raise
    def depends(self,name):
        return any(r[k]["name"]==name for r in self.rules for k in ("lan","wan"))
    def status(self,firewall):
        return {"rules":self.rules,"active":bool(self.rules) and firewall.active,"enabled":firewall.saved["enabled"],"counters":getattr(firewall,"nat_counts",{})}
