#!/usr/bin/env python3
"""Explicit IPv4 transit policy; independent of imported vendor drafts."""
import ipaddress as ip
import json
import os
import re
import secrets
import stat
import subprocess
import time
from pathlib import Path

TABLE="cardinal_forward"
LIMIT=32
ARCHIVE_LIMIT=128
POLICY_FILE_LIMIT=512*1024
ID=re.compile(r"[0-9a-f]{12}\Z")
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")
FORWARD=Path("/proc/sys/net/ipv4/ip_forward")

def normalize(req,interfaces):
    if set(req)!={"action","source","destination","src","dst","protocol","port","verdict","log"} or req["action"]!="fw-add":
        raise ValueError("Invalid rule fields")
    a,b=req["source"],req["destination"]
    if not isinstance(a,str) or not isinstance(b,str) or a==b or a not in interfaces or b not in interfaces:
        raise ValueError("Select two distinct confirmed interfaces")
    if not NAME.fullmatch(a) or not NAME.fullmatch(b):raise ValueError("Invalid interface")
    nets=[]
    for k in ("src","dst"):
        if not isinstance(req[k],str) or "/" not in req[k]:raise ValueError("IPv4 CIDR required")
        nets.append(str(ip.IPv4Network(req[k],strict=True)))
    proto=req["protocol"];port=req["port"]
    if proto not in ("any","tcp","udp","icmp") or not isinstance(port,str):raise ValueError("Invalid service")
    if proto in ("tcp","udp"):
        if not re.fullmatch(r"[0-9]{1,5}(?:-[0-9]{1,5})?",port):raise ValueError("TCP/UDP destination port required")
        p=[int(x) for x in port.split("-")]
        if not 1<=p[0]<=p[-1]<=65535:raise ValueError("Invalid port range")
        port="-".join(str(x) for x in p)
    elif port:raise ValueError("No port for this protocol")
    if req["verdict"] not in ("allow","deny","reject") or type(req["log"])!=bool:raise ValueError("Invalid action")
    return {"source":interfaces[a].copy(),"destination":interfaces[b].copy(),"src":nets[0],"dst":nets[1],"protocol":proto,"port":port,"verdict":req["verdict"],"log":req["log"]}

def enabled_rules(rules):
    # Existing documents have no per-rule flag: preserve their enabled state.
    # Any explicitly malformed flag is excluded by the renderer as well.
    return [r for r in rules if r.get("enabled",True) is True]

def compile_rules(rules,nat_lines=()):
    rules=enabled_rules(rules)
    lines=[f"destroy table ip {TABLE}",f"table ip {TABLE} {{",
           " set alive { type iface_index; flags timeout; timeout 12s; }",
           " chain transit { type filter hook forward priority -10; policy drop;",
           " ct state invalid,untracked counter drop",
           " meta iif != @alive counter drop",
           " meta oif != @alive counter drop"]
    pairs=set()
    for r in rules:
        if r["verdict"]=="allow":
            a,b=r["source"]["name"],r["destination"]["name"]
            if not NAME.fullmatch(a) or not NAME.fullmatch(b):raise ValueError("Invalid pair")
            pairs.update(((a,b),(b,a)))
    for a,b in sorted(pairs):
        lines.append(f'iifname "{a}" oifname "{b}" ct state established,related counter accept')
    for r in rules:
        a,b=r["source"]["name"],r["destination"]["name"]
        if not NAME.fullmatch(a) or not NAME.fullmatch(b) or not ID.fullmatch(r["id"]):raise ValueError("Invalid rule identity")
        expr=f'iifname "{a}" oifname "{b}" ip saddr {r["src"]} ip daddr {r["dst"]}'
        if r["protocol"] in ("tcp","udp"):expr+=f' {r["protocol"]} dport {r["port"]}'
        elif r["protocol"]=="icmp":expr+=" ip protocol icmp"
        expr+=" counter"
        if r["log"]:
            # A separate limited log rule must not rate-limit the actual verdict.
            lines.append(expr.removesuffix(" counter")+f' limit rate 5/second burst 10 packets log prefix "CARDINAL {r["id"]} "')
        verdict={"allow":"accept","deny":"drop","reject":"reject with icmp type admin-prohibited"}[r["verdict"]]
        lines.append(expr+f' {verdict} comment "cfw_{r["id"]}"')
    lines+=[" counter drop"," }",*nat_lines,"}"]
    return "\n".join(lines)+"\n"

class Nft:
    def script(self,text,check=False):
        subprocess.run(["nft",*(["-c"] if check else []),"-f","-"],input=text,text=True,check=True,timeout=8,capture_output=True)
    def install(self,rules,nat_lines=()):
        text=compile_rules(rules,nat_lines);self.script(text,True);self.script(text)
    def refresh(self,indices):
        if any(type(i)!=int or not 1<=i<=2147483647 for i in indices):raise ValueError("Invalid interface index")
        text=f"flush set ip {TABLE} alive\n"
        if indices:text+=f"add element ip {TABLE} alive {{ "+", ".join(f"{i} timeout 12s" for i in sorted(set(indices)))+" }\n"
        self.script(text)
    def forward(self,on):
        value="1" if on else "0"
        if FORWARD.read_text().strip()!=value:FORWARD.write_text(value+"\n")
    def counters(self,prefix="cfw_"):
        r=subprocess.run(["nft","-j","list","table","ip",TABLE],capture_output=True,text=True,check=True,timeout=4)
        counts={}
        for obj in json.loads(r.stdout)["nftables"]:
            rule=obj.get("rule",{});comment=rule.get("comment","")
            if comment.startswith(prefix) and ID.fullmatch(comment[len(prefix):]):
                for e in rule.get("expr",[]):
                    if "counter" in e:counts[comment[len(prefix):]]=e["counter"]
        return counts

def legacy_policy(state):
    """Only enabled rules may be stored in the v0.1.29-visible file."""
    return {"enabled":state["enabled"],"rules":enabled_rules(state["rules"])}

def disabled_drafts(state):
    return [r for r in state["rules"] if r.get("enabled") is False]

def restore_drafts(state,drafts):
    """Reconcile against an older binary's edits without replaying active rules."""
    state={**state,"rules":state["rules"].copy()}
    ids={r["id"] for r in state["rules"]}
    archived=[]
    for rule in drafts:
        if rule.get("enabled") is not False:
            raise ValueError("Invalid disabled draft storage")
        if rule["id"] not in ids and len(state["rules"])<LIMIT:
            state["rules"].append(rule)
            ids.add(rule["id"])
        else:
            archived.append(rule)
    if len(archived)>ARCHIVE_LIMIT:raise ValueError("Too many archived disabled drafts")
    return state,archived

class PolicyStorage:
    """Legacy runtime projection plus a bounded, root-only draft journal.

    The legacy file alone defines active intent. Each journal snapshot must
    project exactly to those bytes' parsed meaning before its order is used.
    An older version can change the legacy file: preserve only disabled
    snapshots in that case, and never restore stale enabled rules.
    """
    def __init__(self,path,atomic):
        self.path=path
        self.journal=path.with_name("firewall-drafts.json")
        self.atomic=atomic

    @staticmethod
    def read_json(path,private=False):
        with path.open("rb") as stream:
            if private and os.name!="nt":
                info=os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
                    raise ValueError("Firewall draft journal must be private")
            raw=stream.read(POLICY_FILE_LIMIT+1)
        if len(raw)>POLICY_FILE_LIMIT:raise ValueError("Firewall storage too large")
        return json.loads(raw)

    @staticmethod
    def rule_list(rules,limit,archive=False):
        if not isinstance(rules,list) or len(rules)>limit:raise ValueError("Invalid firewall rule list")
        ids=set()
        for rule in rules:
            if not isinstance(rule,dict) or not isinstance(rule.get("id"),str) or not ID.fullmatch(rule["id"]) or rule["id"] in ids:
                raise ValueError("Invalid firewall rule ID")
            if (archive or "enabled" in rule) and rule.get("enabled") is not False:
                raise ValueError("Invalid stored firewall rule flag")
            ids.add(rule["id"])

    @classmethod
    def state_shape(cls,state):
        if not isinstance(state,dict) or set(state)!={"enabled","rules"} or type(state["enabled"])!=bool:
            raise ValueError("Invalid stored firewall state")
        cls.rule_list(state["rules"],LIMIT)

    def legacy(self):
        try:state=self.read_json(self.path)
        except FileNotFoundError:state={"enabled":False,"rules":[]}
        self.state_shape(state)
        return state

    def write_journal(self,before,after):
        journal={"schema":1,"before":before,"after":after}
        if len(json.dumps(journal).encode("ascii"))>POLICY_FILE_LIMIT:raise ValueError("Firewall draft journal too large")
        self.atomic(self.journal,journal)

    def read(self):
        state=self.legacy()
        # Unpublished prototype images kept disabled rows inline. Accept them
        # on upgrade, then migrate before the policy starts.
        inline=bool(disabled_drafts(state))
        try:saved=self.read_json(self.journal,private=True)
        except FileNotFoundError:return state,[],inline
        if not isinstance(saved,dict) or set(saved)!={"schema","before","after"} or type(saved["schema"])!=int or saved["schema"]!=1:
            raise ValueError("Invalid firewall draft journal")
        after,before=saved["after"],saved["before"]
        snapshots=[after]+([before] if before is not None else [])
        for snap in snapshots:
            if not isinstance(snap,dict) or set(snap)!={"state","archive"}:
                raise ValueError("Invalid firewall draft snapshot")
            self.state_shape(snap["state"])
            self.rule_list(snap["archive"],ARCHIVE_LIMIT,archive=True)
        if not inline:
            for snap in snapshots:
                if legacy_policy(snap["state"])==state:return snap["state"],snap["archive"],False
        # v0.1.29 edited the projection, or we recovered from a staged
        # generation that cannot be matched. Preserve drafts only. The newest
        # retained version of each draft wins, and none is activated.
        drafts={}
        for snap in snapshots:
            for r in disabled_drafts(snap["state"])+snap["archive"]:
                drafts.setdefault(r["id"],r)
        for r in disabled_drafts(state):drafts.pop(r["id"],None)
        state,archive=restore_drafts(state,drafts.values())
        return state,archive,inline

    def write(self,previous,old_archive,state,archive):
        before=self.legacy()
        projected=legacy_policy(state)
        if before!=legacy_policy(previous) and before!=previous:
            raise ValueError("Saved firewall policy changed; restart the policy worker")
        if self.journal.exists() or disabled_drafts(previous) or disabled_drafts(state) or old_archive or archive:
            current={"state":state,"archive":archive}
            old={"state":previous,"archive":old_archive} if before!=projected else None
            self.write_journal(old,current)
            if before!=projected:
                # The previous generation remains usable if the worker dies
                # or a write fails between the two files.
                self.atomic(self.path,projected)
                try:self.write_journal(None,current)
                except OSError:pass # Both generations are already sufficient.
        elif before!=projected:
            self.atomic(self.path,projected)

class Firewall:
    def __init__(self,engine,atomic,backend=None,nat=None,wan=None):
        self.engine=engine;self.atomic=atomic;self.backend=backend or Nft()
        self.wan=wan
        self.nat=nat;self.nat_counts={}
        self.path=engine.persistent/"firewall.json"
        self.objects=PolicyObjects(engine.persistent/"policy-objects.json",atomic)
        self.storage=PolicyStorage(self.path,atomic)
        self.active=False;self.last=0;self.message="Forwarding disabled";self.counts={}
        self.archive=[];self.inline=False;self.storage_error=None
        try:self.saved,self.archive,self.inline=self.storage.read()
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            self.saved={"enabled":False,"rules":[]}
            self.storage_error="Invalid firewall storage: "+str(exc)[:120]
    def interfaces(self):
        return {name:p["config"] for name,p in self.engine.state["committed"].items() if self.engine.desired.get(name)==p["config"]}
    def validate(self,state):
        if set(state)!={"enabled","rules"} or type(state["enabled"])!=bool or not isinstance(state["rules"],list) or len(state["rules"])>LIMIT:raise ValueError("Invalid policy")
        interfaces=self.interfaces();ids=set();indices=[]
        for r in state["rules"]:
            id=r["id"]
            if not isinstance(id,str) or not ID.fullmatch(id) or id in ids:raise ValueError("Duplicate or invalid rule ID")
            ids.add(id)
            a,b=r["source"]["name"],r["destination"]["name"]
            req={"action":"fw-add","source":a,"destination":b,**{k:r[k] for k in ("src","dst","protocol","port","verdict","log")}}
            if "enabled" in r and r["enabled"] is not False:
                raise ValueError("Invalid rule enabled flag")
            lookup=interfaces if state["enabled"] and r.get("enabled",True) else {a:r["source"],b:r["destination"]}
            plain={k:v for k,v in r.items() if k not in ("objects","enabled")}
            if {**normalize(req,lookup),"id":id}!=plain:raise ValueError("Rule or interface identity changed")
            if "objects" in r:self.objects.verify_rule(r,require_match=r.get("enabled",True))
        if state["enabled"]:
            if self.wan:self.wan.health()
            if self.engine.state["pending"] or not self.engine.backend.management_ready():raise ValueError("Management not ready or interface trial active")
            rules=enabled_rules(state["rules"])
            if not any(r["verdict"]=="allow" for r in rules):
                raise ValueError("Keep at least one enabled allow rule or disable forwarding first")
            for name in sorted({r[k]["name"] for r in rules for k in ("source","destination")}):
                c=interfaces[name];self.engine.verify(c)
                link=self.engine.backend.identity(c)
                if link.get("master") or len(link.get("addr_info",[]))!=1:raise ValueError("Policy interface must have one IPv4 address")
                idx=link.get("ifindex")
                if type(idx)!=int or idx<=0:raise ValueError("Interface index missing")
                indices.append(idx)
            if len(set(indices))!=len(indices):raise ValueError("Duplicate interface indices")
        return indices
    def stop(self):
        self.active=False
        try:self.backend.forward(False)
        finally:
            try:self.backend.refresh([])
            except Exception:pass
    def apply(self,state):
        # Disable forwarding before replacing the table. The expiry gate also
        # closes the dataplane if the worker dies while forwarding is enabled.
        self.stop()
        indices=self.validate(state)
        if self.nat:
            if __package__:
                from .cardinal_nat import compile_nat
            else:
                from cardinal_nat import compile_nat
            nat_rules=self.nat.validate(state) if state["enabled"] else []
            self.backend.install(enabled_rules(state["rules"]),compile_nat(nat_rules))
        else:self.backend.install(enabled_rules(state["rules"]))
        self.counts={};self.nat_counts={}
        if state["enabled"]:
            self.backend.refresh(indices)
            self.backend.forward(True)
            self.active=True
        self.last=time.monotonic()
    def boot(self):
        try:
            if self.storage_error:raise ValueError(self.storage_error)
            if self.inline:
                # Only for the unpublished ISO candidate's interim schema.
                self.stop()
                self.validate(self.saved)
                self.storage.write(self.saved,self.archive,self.saved,self.archive)
                self.inline=False
            self.apply(self.saved)
            self.message="Policy active" if self.active else "Default deny; forwarding disabled"
        except Exception as exc:
            self.stop();self.message="Firewall inactive: "+str(exc)[:160]
    def tick(self):
        if time.monotonic()-self.last<2:return
        self.last=time.monotonic()
        try:
            if self.active:
                if self.nat:self.nat.validate(self.saved)
                self.backend.refresh(self.validate(self.saved))
            self.counts=self.backend.counters()
            if self.nat:self.nat_counts=self.backend.counters("cnat_")
        except Exception as exc:
            self.stop();self.message="Firewall stopped: "+str(exc)[:160]
    def persist(self,state,archive):
        if self.storage_error:raise ValueError(self.storage_error)
        self.storage.write(self.saved,self.archive,state,archive)
        self.saved=state;self.archive=archive

    def change(self,req):
        op=req.get("action")
        if self.storage_error:
            if req=={"action":"fw-disable"}:self.stop()
            raise ValueError(self.storage_error)
        new=json.loads(json.dumps(self.saved))
        if op in ("fw-enable","fw-disable","fw-retry"):
            if set(req)!={"action"}:raise ValueError("Invalid request")
            if op!="fw-retry":new["enabled"]=op=="fw-enable"
        elif op=="fw-add":
            if len(new["rules"])>=LIMIT:raise ValueError("Rule limit reached")
            new["rules"].append({**normalize(req,self.interfaces()),"id":secrets.token_hex(6)})
        elif op in ("fw-remove","fw-up","fw-down","fw-edit","fw-clone","fw-rule-enable","fw-rule-disable"):
            fields={"action","id"}
            if op=="fw-edit":fields.update(("source","destination","src","dst","protocol","port","verdict","log"))
            if set(req)!=fields or not isinstance(req["id"],str) or not ID.fullmatch(req["id"]):
                raise ValueError("Invalid rule request")
            i=next((i for i,r in enumerate(new["rules"]) if r["id"]==req["id"]),None)
            if i is None:raise ValueError("Unknown rule")
            current=new["rules"][i]
            if op in ("fw-edit","fw-clone","fw-rule-enable","fw-rule-disable") and self.engine.state["pending"]:
                raise ValueError("Finish the interface trial before editing policy")
            if op=="fw-remove":new["rules"].pop(i)
            elif op=="fw-clone":
                if len(new["rules"])>=LIMIT:raise ValueError("Rule limit reached")
                new["rules"].insert(i+1,{**current,"id":secrets.token_hex(6),"enabled":False})
            elif op=="fw-edit":
                raw={k:v for k,v in req.items() if k!="id"}
                raw["action"]="fw-add"
                interfaces=self.interfaces()
                rule=normalize(raw,interfaces)
                for k in ("source","destination"):
                    if current[k]["name"]==rule[k]["name"] and current[k]!=rule[k]:
                        raise ValueError("Rule interface identity changed; recreate the rule")
                # Keep object provenance. Only action/logging can be changed on
                # an expanded object rule; a new selector needs a new expansion.
                if "objects" in current and any(rule[k]!=current[k] for k in ("source","destination","src","dst","protocol","port")):
                    raise ValueError("Recreate the object rule to change its selectors")
                new["rules"][i]={**current,**rule}
            elif op=="fw-rule-enable":
                interfaces=self.interfaces()
                if any(interfaces.get(current[k]["name"])!=current[k] for k in ("source","destination")):
                    raise ValueError("Rule interface identity changed; recreate the rule")
                current.pop("enabled",None)
            elif op=="fw-rule-disable":current["enabled"]=False
            else:
                j=i+(-1 if op=="fw-up" else 1)
                if not 0<=j<len(new["rules"]):raise ValueError("Rule already at boundary")
                new["rules"][i],new["rules"][j]=new["rules"][j],new["rules"][i]
        else:raise ValueError("Unknown policy operation")
        # A disable action must work even when stored identities no longer match.
        if op=="fw-disable":
            self.stop();self.persist(new,self.archive)
            self.message="Forwarding disabled";return
        new,archive=restore_drafts(new,self.archive)
        self.validate(new)
        if self.nat and new["enabled"]:self.nat.validate(new)
        if op in ("fw-clone","fw-edit","fw-rule-enable","fw-rule-disable") and enabled_rules(new["rules"])==enabled_rules(self.saved["rules"]):
            # Editing a disabled draft must not interrupt forwarding or reset
            # counters for unrelated runtime rules.
            self.persist(new,archive)
            self.message="Policy saved; runtime unchanged"
            return
        old=self.saved
        try:
            self.apply(new);self.persist(new,archive)
        except Exception:
            self.stop()
            try:
                # Only resume the previous policy when the old projection
                # is still durable (or this was the inline prototype).
                on_disk=self.storage.legacy()
                if on_disk in (legacy_policy(old),old):self.apply(old)
                else:self.message="Policy disk state changed; restart the policy worker"
            except Exception:self.stop()
            raise
        self.message="Policy active" if self.active else "Policy saved; forwarding disabled"
    def append_zone_rules(self,req,zones):
        if self.saved["enabled"] or self.active or self.engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials first")
        rules=zones.expand(req)
        new=json.loads(json.dumps(self.saved))
        if len(new["rules"])+len(rules)>LIMIT:raise ValueError("Zone expansion exceeds firewall rule limit")
        new["rules"].extend({**r,"id":secrets.token_hex(6)} for r in rules)
        self.validate(new)
        self.persist(new,self.archive)
        self.message=f"Saved {len(rules)} explicit interface rules; review before enabling"
    def append_object_rules(self,req):
        if self.saved["enabled"] or self.active or self.engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials first")
        rules=self.objects.expand(req,self.interfaces(),LIMIT-len(self.saved["rules"]))
        new=json.loads(json.dumps(self.saved))
        new["rules"].extend({**r,"id":secrets.token_hex(6)} for r in rules)
        self.validate(new)
        self.persist(new,self.archive)
        self.message=f"Saved {len(rules)} explicit object rules; review before enabling"
    def change_object(self,req):
        if self.saved["enabled"] or self.active or self.engine.state["pending"]:raise ValueError("Disable forwarding and finish interface trials first")
        if self.storage_error:raise ValueError(self.storage_error)
        self.objects.change(req,self.saved["rules"]+self.archive)
    def depends(self,name):
        return any(r[k]["name"]==name for r in self.saved["rules"] for k in ("source","destination"))
    def status(self):
        msg=self.message
        if self.archive:
            msg+=f"; archived disabled drafts: {len(self.archive)} (restored when rule space and IDs permit)"
        return {**self.saved,"active":self.active,"message":msg,"counters":self.counts,"objects":self.objects.saved}


def compile_dynamic(c):
    """Fixed outbound-only policy; no implicit inbound forwarding or local service changes."""
    a,b=c["lan"]["name"],c["wan"]["name"]
    if not NAME.fullmatch(a) or not NAME.fullmatch(b) or a==b:raise ValueError("Invalid dynamic interface pair")
    net=str(ip.IPv4Interface(c["lan"]["address"]).network)
    return "\n".join([
      f"destroy table ip {TABLE}",f"table ip {TABLE} {{",
      " set alive { type iface_index; flags timeout; timeout 12s; }",
      " chain transit { type filter hook forward priority -10; policy drop;",
      " ct state invalid,untracked counter drop",
      " meta iif != @alive counter drop"," meta oif != @alive counter drop",
      f' iifname "{a}" oifname "{b}" ip saddr {net} ct direction original ct state new,established,related counter accept',
      f' iifname "{b}" oifname "{a}" ip daddr {net} ct direction reply ct state established,related counter accept',
      " counter drop"," }",
      " chain nat_post { type nat hook postrouting priority srcnat; policy accept;",
      f' iifname "{a}" oifname "{b}" meta iif @alive meta oif @alive ip saddr {net} counter masquerade',
      " }","}",""])


BUILTIN_ZONES=("LAN","WAN","DMZ","OPT")
ZONE_NAME=re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,30}\Z")
ZONE_LIMIT=16

class Zones:
    """Exclusive logical membership; no kernel bridge or implicit permission."""
    def __init__(self,engine,atomic,dynamic=None):
        self.engine=engine;self.atomic=atomic;self.dynamic=dynamic
        self.path=engine.persistent/"zones.json"
        self.saved=json.loads(self.path.read_text()) if self.path.exists() else {}
        self.validate(self.saved)
    def validate(self,state):
        if not isinstance(state,dict) or len(state)>ZONE_LIMIT:raise ValueError("Invalid zone storage")
        names={x.casefold() for x in BUILTIN_ZONES};members=set()
        for name,items in state.items():
            if not isinstance(name,str) or not ZONE_NAME.fullmatch(name) or name.casefold() in names or not isinstance(items,list) or len(items)>32:raise ValueError("Invalid custom zone")
            names.add(name.casefold())
            for c in items:
                if not isinstance(c,dict) or not isinstance(c.get("name"),str) or not NAME.fullmatch(c["name"]) or c.get("role") not in BUILTIN_ZONES or c["name"] in members:raise ValueError("Invalid or duplicate zone member")
                members.add(c["name"])
    def interfaces(self):
        return {name:p["config"] for name,p in self.engine.state["committed"].items() if self.engine.desired.get(name)==p["config"]}
    def groups(self):
        interfaces=self.interfaces()
        groups={name:[] for name in BUILTIN_ZONES}
        assigned=set()
        for name,items in sorted(self.saved.items()):
            groups[name]=[]
            for c in items:
                key=c["name"];assigned.add(key)
                groups[name].append({"config":c,"valid":interfaces.get(key)==c,"dynamic":False})
        for key,c in sorted(interfaces.items()):
            if key not in assigned:groups[c["role"]].append({"config":c,"valid":True,"dynamic":False})
        if self.dynamic and self.dynamic.saved:
            c=self.dynamic.saved
            groups["WAN"].append({"config":{**c,"role":"WAN"},"valid":bool(self.dynamic.lease),"dynamic":True})
        return groups
    def depends(self,name):
        return any(c["name"]==name for items in self.saved.values() for c in items)
    def change(self,req):
        op=req.get("action")
        fields={"action","zone","name"} if op in ("zone-assign","zone-unassign") else {"action","zone"}
        if set(req)!=fields:raise ValueError("Invalid zone request")
        zone=req["zone"]
        if not isinstance(zone,str) or not ZONE_NAME.fullmatch(zone):raise ValueError("Invalid zone name")
        new=json.loads(json.dumps(self.saved))
        if op=="zone-add":
            if zone.casefold() in {x.casefold() for x in (*BUILTIN_ZONES,*new)} or len(new)>=ZONE_LIMIT:raise ValueError("Duplicate zone or limit reached")
            new[zone]=[]
        elif op=="zone-remove":
            if zone not in new or new[zone]:raise ValueError("Remove members before deleting a custom zone")
            del new[zone]
        elif op=="zone-assign":
            name=req["name"]
            if zone not in new or not isinstance(name,str) or name not in self.interfaces():raise ValueError("Select a custom zone and confirmed static interface")
            if self.depends(name):raise ValueError("Unassign the existing custom zone first")
            c=self.interfaces()[name];self.engine.verify(c);new[zone].append(c)
        elif op=="zone-unassign":
            name=req["name"]
            if zone not in new or not any(c["name"]==name for c in new[zone]):raise ValueError("Unknown custom zone member")
            new[zone]=[c for c in new[zone] if c["name"]!=name]
        else:raise ValueError("Unknown zone action")
        self.validate(new);self.atomic(self.path,new);self.saved=new
    def expand(self,req):
        if set(req)!={"action","source","destination","src","dst","protocol","port","verdict","log"} or req["action"]!="zone-rule-add":raise ValueError("Invalid zone rule")
        a,b=req["source"],req["destination"];groups=self.groups()
        if not isinstance(a,str) or not isinstance(b,str) or a==b or a not in groups or b not in groups:raise ValueError("Select distinct zones")
        if not groups[a] or not groups[b]:raise ValueError("Both zones need members")
        for m in groups[a]+groups[b]:
            if not m["valid"] or m["dynamic"]:raise ValueError("Zone rule expansion requires confirmed static interfaces only")
            self.engine.verify(m["config"])
        interfaces=self.interfaces();out=[]
        for x in groups[a]:
            for y in groups[b]:
                r={**req,"action":"fw-add","source":x["config"]["name"],"destination":y["config"]["name"]}
                out.append(normalize(r,interfaces))
        return out
    def status(self):
        return {"groups":self.groups(),"custom":sorted(self.saved)}


class PolicyObjects:
    """Persistent IPv4 and TCP/UDP objects, with explicit bounded rule expansion."""
    KINDS=("host","subnet","range","tcp","udp","address-group","service-group")
    ADDRESS=("host","subnet","range","address-group")
    SERVICE=("tcp","udp","service-group")
    MAX=64

    def __init__(self,path,atomic):
        self.path=path;self.atomic=atomic
        self.saved=json.loads(path.read_text()) if path.exists() else {}
        self.validate(self.saved)

    @classmethod
    def normalize(cls,kind,value):
        if kind not in cls.KINDS or not isinstance(value,str) or len(value)>1024:
            raise ValueError("Invalid object type or value")
        if kind=="host":return str(ip.IPv4Address(value))
        if kind=="subnet":
            if "/" not in value:raise ValueError("CIDR required")
            return str(ip.IPv4Network(value,strict=True))
        if kind=="range":
            a,b=(ip.IPv4Address(x.strip()) for x in value.split("-"))
            if a>b:raise ValueError("Reversed address range")
            return str(a)+"-"+str(b)
        if kind in ("tcp","udp"):
            if not re.fullmatch(r"[0-9]{1,5}(?:-[0-9]{1,5})?",value):raise ValueError("Invalid port")
            ports=[int(x) for x in value.split("-")]
            if not 1<=ports[0]<=ports[-1]<=65535:raise ValueError("Invalid port range")
            return "-".join(map(str,ports))
        names=[x.strip() for x in value.split(",")]
        if not 1<=len(names)<=16 or len(set(names))!=len(names) or not all(ZONE_NAME.fullmatch(x) for x in names):
            raise ValueError("Select 1-16 distinct member names")
        return ",".join(names)

    @classmethod
    def validate(cls,state):
        if not isinstance(state,dict) or len(state)>cls.MAX:raise ValueError("Invalid object storage")
        names={"any"}
        for name,obj in state.items():
            if not isinstance(name,str) or not ZONE_NAME.fullmatch(name) or name.casefold() in names:raise ValueError("Invalid or duplicate object name")
            names.add(name.casefold())
            if not isinstance(obj,dict) or set(obj)!={"kind","value"} or cls.normalize(obj["kind"],obj["value"])!=obj["value"]:raise ValueError("Invalid object")
        for obj in state.values():
            if obj["kind"] in ("address-group","service-group"):
                allowed=("host","subnet","range") if obj["kind"]=="address-group" else ("tcp","udp")
                if any(m not in state or state[m]["kind"] not in allowed for m in obj["value"].split(",")):raise ValueError("Unknown, nested or incompatible group member")

    def change(self,req,rules):
        op=req.get("action")
        if op not in ("object-save","object-remove") or set(req)!=({"action","name","kind","value"} if op=="object-save" else {"action","name"}):raise ValueError("Invalid object operation")
        name=req["name"]
        if not isinstance(name,str) or not ZONE_NAME.fullmatch(name) or name.casefold()=="any":raise ValueError("Invalid object name")
        if any(name in r.get("objects",{}).values() for r in rules):raise ValueError("Remove referencing firewall rules first")
        if any(o["kind"].endswith("-group") and name in o["value"].split(",") for o in self.saved.values()):raise ValueError("Remove referencing group membership first")
        new=json.loads(json.dumps(self.saved))
        if op=="object-remove":
            if name not in new:raise ValueError("Unknown object")
            del new[name]
        else:new[name]={"kind":req["kind"],"value":self.normalize(req["kind"],req["value"])}
        self.validate(new);self.atomic(self.path,new);self.saved=new

    def resolve(self,name,service=False):
        if not isinstance(name,str):raise ValueError("Invalid object reference")
        if name=="any":return [("any","")] if service else ["0.0.0.0/0"]
        obj=self.saved.get(name)
        if not obj or obj["kind"] not in (self.SERVICE if service else self.ADDRESS):raise ValueError("Unknown or incompatible object")
        k,v=obj["kind"],obj["value"]
        if k.endswith("-group"):return list(dict.fromkeys(x for m in v.split(",") for x in self.resolve(m,service)))
        if service:return [(k,v)]
        if k=="host":return [v+"/32"]
        if k=="subnet":return [v]
        a,b=map(ip.IPv4Address,v.split("-"))
        return [str(n) for n in ip.summarize_address_range(a,b)]

    def verify_rule(self,r,require_match=True):
        refs=r["objects"]
        if not isinstance(refs,dict) or set(refs)!={"src","dst","service"} or any(not isinstance(x,str) or not ZONE_NAME.fullmatch(x) for x in refs.values()):raise ValueError("Invalid object references")
        if require_match and (r["src"] not in self.resolve(refs["src"]) or r["dst"] not in self.resolve(refs["dst"]) or (r["protocol"],r["port"]) not in self.resolve(refs["service"],True)):raise ValueError("Object rule no longer matches")

    def expand(self,req,interfaces,remaining):
        if set(req)!={"action","source","destination","src","dst","service","verdict","log"} or req["action"]!="object-rule-add":raise ValueError("Invalid object rule")
        refs={k:req[k] for k in ("src","dst","service")}
        src,dst,svc=self.resolve(refs["src"]),self.resolve(refs["dst"]),self.resolve(refs["service"],True)
        if len(src)*len(dst)*len(svc)>remaining:raise ValueError("Object expansion exceeds firewall rule limit")
        out=[]
        for a in src:
            for b in dst:
                for proto,port in svc:
                    raw={k:req[k] for k in ("source","destination","verdict","log")}
                    raw.update(action="fw-add",src=a,dst=b,protocol=proto,port=port)
                    out.append({**normalize(raw,interfaces),"objects":refs.copy()})
        return out
