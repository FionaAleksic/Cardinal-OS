#!/usr/bin/env python3
"""Read-only management preview. Never bind an unspecified interface."""
import argparse
import struct
from email import policy
from email.parser import BytesParser
import getpass
import hmac
import secrets
import ssl
import tempfile
from urllib.parse import parse_qs, urlsplit
import sys
if __package__:
    from . import cardinal_auth as auth, cardinal_login as login
else:
    sys.path.insert(0,'/usr/local/lib/cardinal')
    import cardinal_auth as auth
    import cardinal_login as login
import html
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import socket
import subprocess
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

CONFIG = Path("/etc/cardinal/management-interface")
STATE = Path("/run/cardinal-web/status.json")
PORT = 8443
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}\Z")

def selected_interface():
    try:
        value = json.loads(CONFIG.read_text(encoding="ascii"))
    except FileNotFoundError:
        return None
    if not isinstance(value,dict) or set(value) not in ({"interface","mac"},{"interface","mac","mode"}):
        raise ValueError("Invalid management selection")
    name, mac = value["interface"], value["mac"]
    if not isinstance(name,str) or not NAME.fullmatch(name) or name == "lo":
        raise ValueError("Invalid management interface")
    if not isinstance(mac,str) or not re.fullmatch(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}",mac):
        raise ValueError("Invalid management MAC")
    if (Path("/sys/class/net")/name/"address").read_text().strip().lower() != mac:
        raise ValueError("Management interface MAC changed")
    return name

def addresses(name):
    if not name:
        return []
    # -4 suppresses link_type in iproute2 JSON; retain link metadata and filter addr_info below.
    raw = subprocess.check_output(["ip", "-j", "address", "show", "dev", name],
                                  text=True, timeout=3, stderr=subprocess.DEVNULL)
    found = []
    for link in json.loads(raw):
        if link.get("ifname") != name or "UP" not in link.get("flags", []):
            continue
        if link.get("link_type") != "ether":
            continue
        for a in link.get("addr_info", []):
            if a.get("family") != "inet" or a.get("scope") != "global":
                continue
            addr = ipaddress.IPv4Interface(f"{a['local']}/{a['prefixlen']}")
            if not (addr.ip.is_loopback or addr.ip.is_link_local or addr.ip.is_multicast or addr.ip.is_unspecified):
                found.append(addr)
    return sorted(set(found), key=lambda a: (int(a.ip), a.network.prefixlen))

def page(version, host, ip, iface, uptime):
    v,h,a,n,u = map(lambda x: html.escape(str(x), quote=True), (version,host,ip,iface,uptime))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CARDINAL CONTROL</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#0a111c;color:#e5e7eb;font:16px system-ui,sans-serif}}header{{padding:22px 5%;border-bottom:1px solid #34475c;display:flex;align-items:center;gap:16px}}header svg{{width:48px;height:48px}}h1{{font-size:23px;margin:0;color:#f5d99a;letter-spacing:2px}}small,.muted{{color:#a7b5c6}}main{{max-width:1050px;margin:auto;padding:36px 5%}}h2{{font-size:28px;margin:0 0 8px}}h3{{margin:0 0 12px;color:#dCAF64;font-size:15px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px;margin:24px 0}}article{{border:1px solid #34475c;border-radius:12px;background:#101b2a;padding:20px;overflow-wrap:anywhere}}strong{{font-size:20px}}.note{{border-left:3px solid #dcaf64;padding:12px 16px;background:#101b2a}}footer{{border-top:1px solid #34475c;padding:20px 5%;color:#a7b5c6}}a{{color:#f5d99a}}
</style><header><svg viewBox="0 0 80 80" fill="none" stroke="#dcaf64" stroke-width="2"><path d="M40 3 72 21 72 59 40 77 8 59 8 21Z"/><path d="M40 11 65 26 65 54 40 69 15 54 15 26Z"/><path stroke-width="5" d="M53 28 40 20 24 30 24 50 40 60 53 52"/></svg><div><h1>CARDINAL OS</h1><small>CONTROL / v{v}</small></div></header>
<main><h2>System dashboard</h2><p class="muted">Foundation &middot; Read-only management preview</p><div class="grid">
<article><h3>HOSTNAME</h3><strong>{h}</strong></article><article><h3>MANAGEMENT</h3><strong>{a}</strong><p class="muted">{n}</p></article><article><h3>UPTIME</h3><strong>{u}</strong></article><article><h3>WEB SERVICE</h3><strong>Online</strong><p class="muted">HTTPS / 8443</p></article></div>
<article><h3>NETWORK SERVICES</h3><p>Configuration, routing, DHCP and firewall controls are not available in this preview.</p></article>
<p class="note">Isolated lab only. Authentication and HTTPS enabled. Do not expose this service to the Internet or untrusted networks.</p><p><a href="/">Refresh dashboard</a></p></main><footer>Control. Protect. Maintain.</footer></html>"""

_variant = None

def variant_page(path,*args):
    global _variant
    if _variant is None:
        source=Path("/usr/share/cardinal/profiles/bastion-f200/web.py")
        spec=importlib.util.spec_from_file_location("cardinal_bastion_web",source)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _variant=module
    return _variant.render(path,*args)

def profile_name():
    try: return Path("/etc/cardinal/profile").read_text().strip()
    except FileNotFoundError: return "foundation"

def version_string():
    return Path("/etc/cardinal/version").read_text().strip()

UPDATE_PAGE="/ui?section=Maintenance&group=File+Manager&page=File+Manager&tab=Firmware+Management"
UPDATE_MAX=4*1024*1024

def update_request(op,payload=b""):
    raw=op+payload
    if len(raw)>UPDATE_MAX+1: raise ValueError("Update package too large")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(4)
        conn.connect("/run/cardinal-update/control.sock")
        conn.sendall(struct.pack("!I",len(raw))+raw)
        if conn.recv(2)!=b"OK": raise OSError("Update worker unavailable")

def update_panel(version,csrf):
    try:
        state=json.loads(Path("/var/lib/cardinal-update/status.json").read_text())
    except (OSError,ValueError): state={"state":"idle"}
    if not isinstance(state,dict): state={"state":"unavailable"}
    e=lambda v:html.escape(str(v),quote=True)
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,label):
        return f'<form method="post" action="/update/{op}">{token}<button type="submit">{label}</button></form>'
    info=" · ".join(e(state[k]) for k in ("state","scope","target","message") if k in state)
    return (f'<section class="panel"><h2>Firmware Status</h2><p>Firmware application version: v{e(version)}</p>'
        f'<p>Status: {info}</p><p><a href="{e(UPDATE_PAGE)}">Refresh status</a></p>'
        '<p>CUP v2 supports signed application and allowlisted network-system updates. Network updates temporarily restart DHCP and require healthy confirmed interfaces. Boot partitions, kernel and Debian packages are not replaced. Live changes are temporary.</p></section>'
        '<section class="panel"><h2>Online Firmware Upgrade</h2><p>Development channel · BASTION F 200 · GitHub Releases</p>'
        +form("check","Check for Updates")
        +(form("install","Install Verified Update") if state.get("state")=="available" else "")
        +'</section><section class="panel"><h2>Local Firmware Upgrade</h2>'
        f'<form method="post" action="/update/upload" enctype="multipart/form-data">{token}'
        '<input type="file" name="package" accept=".cup" required><button type="submit">Upload and Install</button></form></section>'
        '<section class="panel"><h2>Previous Firmware Version</h2><p>Restore last backed-up application and supported system files; settings are retained.</p>'
        +form("rollback","Rollback")+'</section>')


# Configuration files are treated as inert data, never shell commands.
CONFIG_PAGE="/ui?section=Maintenance&group=File+Manager&page=File+Manager&tab=Configuration+File"
CONFIG_MAX=1024*1024
CONFIG_LIMIT=32
CONFIG_ID=re.compile(r"[0-9a-f]{24}\Z")
CONFIG_NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\.conf\Z")
CONFIG_CATEGORIES=(
 ("Interface mappings",r"interface-name\s+"),
 ("Interfaces",r"interface\s+"),
 ("DHCP pools",r"ip dhcp pool\s+"),
 ("IPv4 address objects",r"address-object\s+"),
 ("IPv6 address objects",r"address6-object\s+"),
 ("Address groups",r"object-group address\s+"),
 ("Services",r"service-object\s+"),
 ("Service groups",r"object-group service\s+"),
 ("Zones",r"zone\s+"),
 ("IPv4 firewall rules",r"secure-policy\s+\d+\s*$"),
 ("IPv6 firewall rules",r"secure-policy6\s+\d+\s*$"),
 ("NAT rules",r"ip virtual-server\s+"),
 ("Static routes",r"ip route\s+\d"),
 ("Policy routes",r"policy\s+\d+\s*$"),
 ("VPN policies",r"(?:ikev2|isakmp|sslvpn) policy\s+|crypto map\s+"),
 ("User declarations",r"username\s+\S+\s+(?:encrypted-password|user-type)\s+"),
)
def inspect_config(raw):
    if not 0<len(raw)<=CONFIG_MAX: raise ValueError("Invalid configuration size")
    text=raw.decode("utf-8-sig")
    if any(ord(c)<32 and c not in "\r\n\t" for c in text) or "\x7f" in text:
        raise ValueError("Invalid control character")
    lines=text.splitlines()
    model=next((x[8:].strip() for x in lines if x.startswith("! model:")),None)
    firmware=next((x[19:].strip() for x in lines if x.startswith("! firmware version:")),None)
    if model!="USG FLEX 200" or not firmware or len(firmware)>80:
        raise ValueError("Expected USG FLEX 200 configuration header")
    counts={n:sum(bool(re.match(pattern,x)) for x in lines) for n,pattern in CONFIG_CATEGORIES}
    commands=sum(bool(x.strip()) and not x.lstrip().startswith("!") for x in lines)
    if not commands: raise ValueError("Empty configuration")
    return {"model":model,"firmware":firmware,"lines":len(lines),"commands":commands,
            "counts":counts,"sha256":__import__("hashlib").sha256(raw).hexdigest(),
            "bytes":len(raw),"state":"draft-only"}

def config_store():
    persistent=Path("/var/lib/cardinal-config")
    if persistent.is_dir() and os.access(persistent,os.W_OK):
        root=persistent
    else:
        root=Path("/run/cardinal-web/config-files")
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    return root

def config_atomic(path,data):
    fd,tmp=tempfile.mkstemp(prefix=".config-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,0o600);os.replace(tmp,path)
        if os.name!="nt":
            d=os.open(path.parent,os.O_RDONLY)
            try: os.fsync(d)
            finally: os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def config_index(root):
    p=root/"index.json"
    try: result=json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError: return {"schema":1,"draft":None,"files":{}}
    if result.get("schema")!=1 or not isinstance(result.get("files"),dict):
        raise ValueError("Invalid config index")
    return result

def config_write_index(root,index):
    config_atomic(root/"index.json",json.dumps(index,sort_keys=True).encode())

def config_item(root,index,id):
    if not CONFIG_ID.fullmatch(id) or id not in index["files"]:
        raise ValueError("Unknown configuration")
    record=index["files"][id]
    raw=(root/(id+".conf")).read_bytes()
    if inspect_config(raw)["sha256"]!=record["sha256"]: raise ValueError("Stored configuration checksum mismatch")
    return record,raw

def config_save(root,index,name,raw):
    if not CONFIG_NAME.fullmatch(name): raise ValueError("Invalid filename")
    record=inspect_config(raw)
    if len(index["files"])>=CONFIG_LIMIT: raise ValueError("Configuration storage limit reached")
    id=secrets.token_hex(12)
    record.update({"name":name,"created":int(time.time())})
    config_atomic(root/(id+".conf"),raw)
    index["files"][id]=record
    try: config_write_index(root,index)
    except Exception:
        (root/(id+".conf")).unlink(missing_ok=True)
        raise
    return id

def config_action(root,op,fields,payload=b""):
    index=config_index(root)
    if op=="upload":
        return config_save(root,index,fields["name"],payload)
    id=fields.get("id","")
    record,raw=config_item(root,index,id)
    if op=="select":
        index["draft"]=id
        config_write_index(root,index)
    elif op=="backup":
        return config_save(root,index,"backup-"+record["name"][:65].removesuffix(".conf")+".conf",raw)
    elif op=="delete":
        if index["draft"]==id: raise ValueError("Selected draft cannot be deleted")
        del index["files"][id];config_write_index(root,index)
        (root/(id+".conf")).unlink(missing_ok=True)
    else: raise ValueError("Unknown operation")

def config_panel(csrf):
    e=lambda v:html.escape(str(v),quote=True)
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    try:
        root=config_store();index=config_index(root)
    except (OSError,ValueError):
        return '<section class="panel"><h2>Configuration File</h2><p>Storage unavailable.</p></section>'
    def action(op,label,id):
        return f'<form method="post" action="/config/{op}">{token}<input type="hidden" name="id" value="{e(id)}"><button type="submit">{label}</button></form>'
    rows=[]
    for id,r in index["files"].items():
        rows.append(f'<tr><td>{e(r["name"])}</td><td>{e(r["firmware"])}</td><td>{r["bytes"]}</td><td>{"Selected draft" if index["draft"]==id else "Stored"}</td><td><a href="/config/download?id={e(id)}">Download</a> '+action("select","Restore as draft",id)+action("backup","Backup",id)+(action("delete","Delete",id) if index["draft"]!=id else "")+'</td></tr>')
    detail=""
    if index["draft"] in index["files"]:
        r=index["files"][index["draft"]]
        detail='<section class="panel"><h2>Selected draft — not active</h2><p>'+e(r["name"])+'</p><table><tbody>'+''.join(f'<tr><td>{e(k)}</td><td>{v}</td></tr>' for k,v in r["counts"].items())+'</tbody></table><p>Counts describe recognized syntax, not implemented services. All original commands are preserved without execution. <a href="/api/v1/config/draft">Structured configuration and dependency warnings (JSON)</a>.</p></section>'
    live="boot=live" in Path("/proc/cmdline").read_text().split() if Path("/proc/cmdline").is_file() else False
    mode=("Live storage — lost at reboot" if live else "Persistent device storage") if root==Path("/var/lib/cardinal-config") else "Temporary storage — lost on web service restart. Run cardinal-management config-storage-setup as root for persistence on installed systems."
    return ('<section class="panel"><h2>Configuration File</h2><p>'+e(mode)+'</p><p>USG FLEX 200 .conf archive. Contains sensitive data: restrict access. Header and file integrity checked; full vendor syntax and semantics are not validated. No imported settings are applied to Linux or Zyxel.</p><table><thead><tr><th>File Name</th><th>Firmware</th><th>Size (bytes)</th><th>Status</th><th>Actions</th></tr></thead><tbody>'+(''.join(rows) or '<tr><td colspan="5">No configuration files</td></tr>')+'</tbody></table></section>'
      '<section class="panel"><h2>Upload Configuration File</h2><form method="post" action="/config/upload" enctype="multipart/form-data">'+token+'<input type="file" name="package" accept=".conf" required><button type="submit">Upload</button></form><p>Maximum 1 MiB per file, 32 files. Download returns original bytes, including unsupported commands.</p></section>'+detail)

def configure_storage():
    # Optional one-time migration for systems updated with the older CUP engine.
    # No imported configuration or password is involved.
    if os.geteuid()!=0: raise ValueError("Root required")
    if "boot=live" in Path("/proc/cmdline").read_text().split():
        raise ValueError("Use the new ISO for live storage; live state is temporary")
    if (Path("/run/cardinal-web/config-files")/"index.json").exists():
        raise ValueError("Download existing temporary files before migration; delete or move them locally before restarting")
    drop=Path("/etc/systemd/system/cardinal-web.service.d/30-config-storage.conf")
    drop.parent.mkdir(parents=True,exist_ok=True)
    config_atomic(drop,b"[Service]\nStateDirectory=cardinal-config\nStateDirectoryMode=0700\n")
    os.chmod(drop,0o644)
    subprocess.run(["systemctl","daemon-reload"],check=True)
    subprocess.run(["systemctl","restart","cardinal-web.service"],check=True)
    print("Persistent configuration storage enabled. Upload files after this restart.")


# Schema 1: a lossless vendor source plus a structured, non-executable projection.
# Only allowlisted fields are projected. Credentials and unsupported lines stay opaque.
DRAFT_KINDS=("address","address6","address-group","service","service-group","zone","port","interface","vlan","ppp","trunk","dhcp","route","policy-route","nat","firewall","firewall6","hostname","domainname")
DRAFT_HEADERS=(
 ("address-group",r"object-group address (\S+)"),
 ("service-group",r"object-group service (\S+)"),
 ("address6",r"address6-object (\S+)(?: (.*))?"),
 ("address",r"address-object (\S+)(?: (.*))?"),
 ("service",r"service-object (\S+)(?: (.*))?"),
 ("zone",r"zone (\S+)"),
 ("port",r"interface-name (\S+) (\S+)"),
 ("trunk",r"interface-group (\S+)"),
 ("interface",r"interface (\S+)"),
 ("dhcp",r"ip dhcp pool (\S+)"),
 ("route",r"ip route (\d\S*) (.*)"),
 ("policy-route",r"policy (\d+)"),
 ("nat",r"ip virtual-server (\S+)(?: (.*))?"),
 ("firewall",r"secure-policy (\d+|default-rule)(?: (.*))?"),
 ("firewall6",r"secure-policy6 (\d+|default-rule)(?: (.*))?"),
 ("hostname",r"hostname (\S+)"),
 ("domainname",r"domainname (\S+)"),
)
DRAFT_FIELDS={
 "address-group":("address-object","object-group","description"),
 "service-group":("service-object","object-group","description"),
 "zone":("interface","crypto","sslvpn"),
 "interface":("ip address","ip gateway","ip dhcp-pool","type","mtu","shutdown","description","port","vlan-id","account"),
 "vlan":("ip address","ip gateway","ip dhcp-pool","type","mtu","shutdown","description","port","vlan-id"),
 "ppp":("shutdown","account","type","description"),
 "trunk":("interface","algorithm","loadbalancing-index"),
 "dhcp":("network","default-router","first-dns-server","second-dns-server","third-dns-server","starting-address","lease","host","hardware-address","client-name"),
 "policy-route":("description","source","destination","service","next-hop","snat","tunnel","dscp","deactivate"),
 "firewall":("name","description","from","to","sourceip","destinationip","service","action","no activate","activate","log","cf-profile","user"),
 "firewall6":("name","description","from","to","sourceip","destinationip","service","action","no activate","activate","log","user"),
}
DRAFT_PAGES={
 ("Network","Interface","Port"):("port",),
 ("Network","Interface","Ethernet"):("interface","dhcp"),
 ("Network","Interface","VLAN"):("vlan",),
 ("Network","Interface","PPP"):("ppp",),
 ("Network","Interface","Trunk"):("trunk",),
 ("Network","Routing","Static Route"):("route",),
 ("Network","Routing","Policy Route"):("policy-route",),
 ("Network","NAT","NAT"):("nat",),
 ("Object","Address/Geo IP","Address"):("address","address6"),
 ("Object","Address/Geo IP","Address Group"):("address-group",),
 ("Object","Service","Service"):("service",),
 ("Object","Service","Service Group"):("service-group",),
 ("Object","Zone","Zone"):("zone",),
 ("Security Policy","Policy Control","Policy"):("firewall","firewall6"),
 ("System","Host Name","Host Name"):("hostname","domainname"),
}
def draft_model(raw):
    meta=inspect_config(raw)
    records=[]; current=None; unknown=0
    for i,line_raw in enumerate(raw.splitlines()):
        line=line_raw.decode("utf-8-sig" if i==0 else "utf-8").rstrip()
        if not line.strip() or line.lstrip().startswith("!"):
            if line.lstrip().startswith("!"): current=None
            continue
        if line[0].isspace():
            if current is None: unknown+=1;continue
            val=line.strip()
            for field in sorted(DRAFT_FIELDS.get(current["kind"],()),key=len,reverse=True):
                if val==field or val.startswith(field+" "):
                    current["fields"].setdefault(field,[]).append(val[len(field):].strip())
                    break
            else: unknown+=1
            continue
        current=None
        for kind,pattern in DRAFT_HEADERS:
            m=re.fullmatch(pattern,line)
            if not m: continue
            name=m.group(1)
            if kind=="interface":
                if name.startswith("vlan"): kind="vlan"
                elif name.endswith("_ppp"): kind="ppp"
            value=m.group(2) if len(m.groups())>1 else ""
            current={"kind":kind,"name":name,"value":value or "","line":i+1,"fields":{}}
            records.append(current)
            if len(records)>10000: raise ValueError("Too many structured declarations")
            break
        else: unknown+=1
    model={"schema":1,"state":"draft-only","source_sha256":meta["sha256"],"model":meta["model"],"firmware":meta["firmware"],"records":records,"opaque_lines":unknown}
    model["warnings"]=draft_dependencies(records)
    return model

def draft_dependencies(records):
    # Report unresolved local references; firmware built-ins may satisfy them.
    names={k:set() for k in DRAFT_KINDS}
    for r in records: names[r["kind"]].add(r["name"])
    addr=names["address"]|names["address6"]|names["address-group"]|{"any"}
    svc=names["service"]|names["service-group"]|{"any"}
    zones=names["zone"]|{"any","ALL","ZyWALL"}
    ifaces=names["interface"]|names["vlan"]|names["ppp"]|{r["value"] for r in records if r["kind"]=="port"}
    warnings=[]; seen=set()
    for r in records:
        k=r["kind"]; f=r["fields"]; key=(k,r["name"])
        if key in seen: warnings.append({"line":r["line"],"field":"name","reference":r["name"],"reason":"duplicate declaration"})
        seen.add(key)
        checks=[]
        if k=="address-group": checks=[("address-object",addr),("object-group",names["address-group"])]
        elif k=="service-group": checks=[("service-object",svc),("object-group",names["service-group"])]
        elif k in ("firewall","firewall6"): checks=[("sourceip",addr),("destinationip",addr),("service",svc),("from",zones),("to",zones)]
        elif k=="policy-route": checks=[("source",addr),("destination",addr),("service",svc)]
        elif k in ("interface","vlan"): checks=[("ip dhcp-pool",names["dhcp"]),("port",ifaces)]
        elif k=="zone": checks=[("interface",ifaces)]
        if k=="address" and r["value"].split()[:1] in (["interface-ip"],["interface-subnet"]):
            parts=r["value"].split()
            if len(parts)==2 and parts[1] not in ifaces:
                warnings.append({"line":r["line"],"field":"interface","reference":parts[1],"reason":"not declared locally; may be built-in"})
        for field,allowed in checks:
            for v in f.get(field,[]):
                if v and v not in allowed:
                    warnings.append({"line":r["line"],"field":field,"reference":v,"reason":"not declared locally; may be built-in"})
    return warnings

def draft_current(root):
    index=config_index(root)
    id=index.get("draft")
    if not id: return None
    record,raw=config_item(root,index,id)
    model=draft_model(raw)
    model.update({"id":id,"filename":record["name"]})
    return model

def draft_value(kind,value):
    # Only existing address/service declarations can be edited. No new commands,
    # renaming, control characters, secrets, or unsupported grammar.
    if len(value)>255 or not value.isascii() or not re.fullmatch(r"[A-Za-z0-9_.:/ -]+",value):
        raise ValueError("Invalid object value")
    p=value.split()
    if kind=="address":
        if len(p)==1:
            v=p[0]
            if "-" in v:
                a,b=v.split("-",1)
                if ipaddress.IPv4Address(a)>ipaddress.IPv4Address(b): raise ValueError("Reversed range")
            elif "/" in v: ipaddress.IPv4Network(v,strict=True)
            else: ipaddress.IPv4Address(v)
        elif len(p)==2 and p[0]=="fqdn":
            if not re.fullmatch(r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.?",p[1]): raise ValueError("Invalid FQDN")
        else: raise ValueError("Unsupported address type")
    elif kind=="service":
        if len(p) in (3,4) and p[0] in ("tcp","udp") and p[1]==("eq" if len(p)==3 else "range"):
            if not all(x.isdecimal() and 1<=int(x)<=65535 for x in p[2:]) or int(p[2])>int(p[-1]):
                raise ValueError("Invalid port")
        elif len(p)==2 and p[0]=="protocol" and p[1].isdecimal() and 0<=int(p[1])<=255: pass
        else: raise ValueError("Unsupported service type")
    else: raise ValueError("Unsupported edit")
    return " ".join(p)

def draft_edit(root,id,line,value):
    index=config_index(root)
    if index.get("draft")!=id: raise ValueError("Draft changed; reload")
    record,raw=config_item(root,index,id)
    model=draft_model(raw)
    obj=next((x for x in model["records"] if x["line"]==line),None)
    if not obj or obj["kind"] not in ("address","service"): raise ValueError("Object not editable")
    # Refuse editing unknown original syntax, ambiguous duplicate names or dependent-interface objects.
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}",obj["name"]): raise ValueError("Unsupported object name")
    draft_value(obj["kind"],obj["value"])
    if not object_safe_block(raw,obj): raise ValueError("Unsupported object block")
    object_name(obj["name"])
    if len(object_matches(model,obj["kind"],obj["name"]))!=1:
        raise ValueError("Ambiguous declaration")
    value=draft_value(obj["kind"],value)
    lines=raw.splitlines(keepends=True)
    original=lines[line-1]
    ending=b"\r\n" if original.endswith(b"\r\n") else b"\n" if original.endswith(b"\n") else b"\r" if original.endswith(b"\r") else b""
    prefix=("address-object" if obj["kind"]=="address" else "service-object")+" "+obj["name"]+" "
    lines[line-1]=(prefix+value).encode("utf-8")+ending
    changed=b"".join(lines)
    name="revision-"+secrets.token_hex(4)+".conf"
    new=config_save(root,index,name,changed)
    # Original remains in archive and may be reselected for rollback.
    index["draft"]=new
    config_write_index(root,index)
    return new


OBJECT_TYPES={"address":"address-object","service":"service-object","address-group":"object-group address","service-group":"object-group service","zone":"zone"}
OBJECT_NAME=re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,62}\Z")
OBJECT_RESERVED={"any","all","zywall","default","none","self","null"}
OBJECT_GROUPS={"address-group","service-group","zone"}

def object_name(name):
    if not OBJECT_NAME.fullmatch(name) or name.lower() in OBJECT_RESERVED:
        raise ValueError("Invalid or reserved object name")
    return name

def object_namespace(kind):
    if kind in ("address","address6","address-group"): return "address"
    if kind in ("service","service-group"): return "service"
    return kind

def object_matches(model,kind,name):
    return [r for r in model["records"] if object_namespace(r["kind"])==object_namespace(kind) and r["name"].casefold()==name.casefold()]

def object_block(raw,obj):
    lines=raw if isinstance(raw,list) else raw.splitlines(keepends=True)
    start=obj["line"]-1
    end=start+1
    while end<len(lines) and lines[end].startswith((b" ",b"\t")) and lines[end].strip() and not lines[end].lstrip().startswith(b"!"):
        end+=1
    return lines,start,end

def object_references(raw,obj):
    # Conservative lexical count, including opaque commands and other definitions.
    # This can overcount, but never silently assumes an unsupported command is safe.
    lines,start,end=object_block(raw,obj)
    pattern=re.compile(r"(?<![A-Za-z0-9_.-])"+re.escape(obj["name"])+r"(?![A-Za-z0-9_.-])",re.I)
    return [i+1 for i,line in enumerate(lines) if not start<=i<end and not line.lstrip().startswith(b"!") and pattern.search(line.decode("utf-8-sig" if i==0 else "utf-8"))]

def object_members(model,kind,name,value):
    if len(value)>2048 or any(c in value for c in "\r\n\0"):
        raise ValueError("Invalid membership")
    members=[x.strip() for x in value.split(",")] if value.strip() else []
    if len(members)>64 or len(set(x.casefold() for x in members))!=len(members):
        raise ValueError("Too many or duplicate members")
    if kind=="zone":
        allowed={r["name"] for r in model["records"] if r["kind"] in ("interface","vlan","ppp","trunk")}
        for r in model["records"]:
            if r["kind"]=="zone" and r["name"]!=name:
                if set(members)&set(r["fields"].get("interface",[])):
                    raise ValueError("Interface already assigned to another zone")
        if any(not OBJECT_NAME.fullmatch(m) or m not in allowed for m in members):
            raise ValueError("Interface must exist in the draft")
        return [("interface",m) for m in members]
    itemkind="address" if kind=="address-group" else "service"
    records=model["records"]
    result=[]
    graph={r["name"]:r["fields"].get("object-group",[]) for r in records if r["kind"]==kind}
    for m in members:
        group=m.startswith("group:")
        target=m[6:] if group else m
        if not OBJECT_NAME.fullmatch(target): raise ValueError("Invalid member")
        match=object_matches(model,itemkind,target)
        if len(match)!=1 or match[0]["name"]!=target or match[0]["kind"]!=(kind if group else itemkind):
            raise ValueError("Member must be a unique declared object of the correct type")
        if group:
            todo=[target]; seen=set()
            while todo:
                cur=todo.pop()
                if cur==name: raise ValueError("Cyclic group")
                if cur not in seen:
                    seen.add(cur);todo.extend(graph.get(cur,[]))
        result.append(("object-group" if group else itemkind+"-object",target))
    return result

def object_member_text(obj):
    f=obj["fields"]
    if obj["kind"]=="zone": return ", ".join(f.get("interface",[]))
    field="address-object" if obj["kind"]=="address-group" else "service-object"
    return ", ".join(f.get(field,[])+["group:"+v for v in f.get("object-group",[])])

def object_safe_block(raw,obj):
    lines,start,end=object_block(raw,obj)
    # Do not delete or rewrite unknown attributes, comments or special vendor forms.
    kind=obj["kind"]
    if kind not in OBJECT_TYPES or not OBJECT_NAME.fullmatch(obj["name"]) or obj["name"].lower() in OBJECT_RESERVED:
        return False
    if kind not in OBJECT_GROUPS:
        try: draft_value(kind,obj["value"])
        except ValueError: return False
        return end==start+1
    allowed=("interface",) if kind=="zone" else ("object-group","address-object" if kind=="address-group" else "service-object")
    return all(any(re.fullmatch(re.escape(k)+r" [A-Za-z][A-Za-z0-9_.-]{0,62}",ln.decode("utf-8").strip()) for k in allowed) for ln in lines[start+1:end])

def object_revision(root,index,raw):
    draft_model(raw)
    new=config_save(root,index,"revision-"+secrets.token_hex(4)+".conf",raw)
    index["draft"]=new
    config_write_index(root,index)
    return new

def object_new_draft(root):
    index=config_index(root)
    if index.get("draft"): raise ValueError("A draft is already selected")
    # Synthetic vendor-shaped document, never a production startup configuration.
    raw=b"! model: USG FLEX 200\n! firmware version: 5.39(ABUI.1)\n! CARDINAL synthetic object draft - incomplete device configuration\n!\nhostname cardinal\n!\n"
    return object_revision(root,index,raw)

def object_change(root,id,op,kind,name,value=""):
    index=config_index(root)
    if index.get("draft")!=id or not id: raise ValueError("Draft changed; reload")
    if kind not in OBJECT_TYPES: raise ValueError("Unsupported object type")
    object_name(name)
    _,raw=config_item(root,index,id)
    model=draft_model(raw)
    matches=object_matches(model,kind,name)
    obj=matches[0] if len(matches)==1 and matches[0]["kind"]==kind and matches[0]["name"]==name else None
    if op=="add":
        if matches: raise ValueError("Duplicate object name")
        # No assumption about firmware built-ins beyond the explicit reserved set.
    elif op in ("members","remove"):
        if not obj or not object_safe_block(raw,obj): raise ValueError("Unsupported or ambiguous object block")
    else: raise ValueError("Unknown action")
    if op=="remove":
        if object_references(raw,obj): raise ValueError("Object has references; remove dependencies first")
        lines,start,end=object_block(raw,obj)
        del lines[start:end]
        return object_revision(root,index,b"".join(lines))
    if op=="members" and kind not in OBJECT_GROUPS: raise ValueError("Not a group or zone")
    if kind in OBJECT_GROUPS:
        members=object_members(model,kind,name,value)
        body=[OBJECT_TYPES[kind]+" "+name]+[" "+key+" "+member for key,member in members]
    else:
        body=[OBJECT_TYPES[kind]+" "+name+" "+draft_value(kind,value)]
    if obj:
        lines,start,end=object_block(raw,obj)
        ending=b"\r\n" if lines[start].endswith(b"\r\n") else b"\r" if lines[start].endswith(b"\r") else b"\n"
        lines[start:end]=[x.encode()+ending for x in body]
        changed=b"".join(lines)
    else:
        ending=b"\r\n" if b"\r\n" in raw else b"\n"
        changed=raw+(b"" if raw.endswith((b"\n",b"\r")) else ending)+b"!"+ending+ending.join(x.encode() for x in body)+ending+b"!"+ending
    return object_revision(root,index,changed)

def object_form(csrf,id,op,kind="",name="",value="",label="",editable=False):
    e=lambda v:html.escape(str(v),quote=True)
    fields={"csrf":csrf,"id":id}
    if op!="new":
        fields.update({"kind":kind})
        if op!="add": fields["name"]=name
    h="".join(f'<input type="hidden" name="{k}" value="{e(v)}">' for k,v in fields.items())
    if op=="add": h+='<input name="name" aria-label="Object name" placeholder="Object name" maxlength="63" required>'
    if editable:
        h+=f'<input name="value" aria-label="Value or members" maxlength="2048" value="{e(value)}" placeholder="Value or comma-separated members">'
    return f'<form method="post" action="/config/object-{op}">{h}<button type="submit">{e(label)}</button></form>'

def object_toolbar(kinds,csrf,model):
    if model is None:
        return object_form(csrf,"","new",label="Create empty object draft")
    supported=[k for k in kinds if k in OBJECT_TYPES]
    if not supported:return ""
    return '<section class="panel"><h2>Add object</h2><p>Names must be unique within the object family. For groups, enter comma-separated existing names; use group:NAME for nested groups. For zones, enter existing interface names. Empty membership is a draft only. Address examples: 192.0.2.10, 192.0.2.0/24, fqdn example.org. Service examples: tcp eq 443, udp range 1000 1005.</p>'+''.join('<div>'+html.escape(k)+': '+object_form(csrf,model["id"],"add",k,label="Add "+k,editable=True)+'</div>' for k in supported)+'</section>'

def draft_panel(kinds,csrf):
    e=lambda v:html.escape(str(v),quote=True)
    try: root=config_store(); model=draft_current(root)
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Imported configuration</h2><p>Draft unavailable.</p></section>'
    if model is None:
        return '<section class="panel"><h2>Imported configuration</h2><p>No draft selected. <a href="'+e(CONFIG_PAGE)+'">Import a configuration file</a> first, or create a synthetic object draft.</p>'+object_toolbar(kinds,csrf,None)+'</section>'
    _,source=config_item(root,config_index(root),model["id"])
    from collections import Counter
    counts=Counter((object_namespace(r["kind"]),r["name"].casefold()) for r in model["records"])
    source_lines=source.splitlines(keepends=True)
    refindex={}
    for n,ln in enumerate(source_lines,1):
        if ln.lstrip().startswith(b"!"): continue
        for word in set(re.findall(r"[A-Za-z0-9_.-]+",ln.decode("utf-8-sig" if n==1 else "utf-8").lower())):
            refindex.setdefault(word,[]).append(n)
    rows=[]
    for r in model["records"]:
        if r["kind"] not in kinds: continue
        fields="; ".join(k+": "+", ".join(v) for k,v in r["fields"].items())
        edit=""
        try:
            draft_value(r["kind"],r["value"])
            if counts[(object_namespace(r["kind"]),r["name"].casefold())]==1 and OBJECT_NAME.fullmatch(r["name"]) and r["name"].lower() not in OBJECT_RESERVED:
                edit=f'<form method="post" action="/config/edit"><input type="hidden" name="csrf" value="{e(csrf)}"><input type="hidden" name="id" value="{e(model["id"])}"><input type="hidden" name="line" value="{r["line"]}"><input aria-label="Object value" name="value" maxlength="255" required value="{e(r["value"])}"><button type="submit">Save revision</button></form>'
        except ValueError: pass
        # For display, count matching lines excluding the declaration and its children.
        if r["kind"] in OBJECT_TYPES:
            _,start,end=object_block(source_lines,r)
            refs=[n for n in refindex.get(r["name"].lower(),[]) if not start<n<=end]
        else: refs=[]
        if r["kind"] in OBJECT_TYPES and counts[(object_namespace(r["kind"]),r["name"].casefold())]==1 and object_safe_block(source_lines,r):
            if r["kind"] in OBJECT_GROUPS:
                edit+=object_form(csrf,model["id"],"members",r["kind"],r["name"],object_member_text(r),"Save members",True)
            if not refs:
                edit+=object_form(csrf,model["id"],"remove",r["kind"],r["name"],label="Remove in new revision")
        fields+=(" | " if fields else "")+f"Reference lines: {len(refs)}" if r["kind"] in OBJECT_TYPES else ""
        rows.append(f'<tr><td>{e(r["kind"])}</td><td>{e(r["name"])}</td><td>{e(r["value"])}</td><td>{e(fields)}</td><td>{edit}</td></tr>')
    return object_toolbar(kinds,csrf,model)+('<section class="panel"><h2>Imported configuration — DRAFT ONLY</h2><p>'+e(model["filename"])+'</p><p>No changes are applied to the device. Edits create a new archived revision; unsupported source lines remain intact.</p><p><a href="'+e(CONFIG_PAGE)+'">Configuration files</a> · <a href="/api/v1/config/draft">Structured JSON</a> · <a href="/config/download?id='+e(model["id"])+'">Export current draft (.conf)</a></p><table><thead><tr><th>Type</th><th>Name</th><th>Value</th><th>Properties</th><th>Edit</th></tr></thead><tbody>'+(''.join(rows) or '<tr><td colspan="5">No matching declarations</td></tr>')+'</tbody></table><p>Dependency warnings: '+str(len(model["warnings"]))+' (not a complete vendor validation). See JSON for details.</p></section>')


NETWORK_PAGE="/ui?section=Configuration&group=Network&page=Interface&tab=Ethernet"
NETWORK_STATE=Path("/run/cardinal-interface/status.json")

def network_request(req):
    raw=json.dumps(req).encode()
    if len(raw)>4096:raise ValueError("Request too large")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(30)
        conn.connect("/run/cardinal-interface/control.sock")
        conn.sendall(struct.pack("!I",len(raw))+raw)
        with conn.makefile("rb") as f:reply=json.loads(f.readline(4096))
    if not reply.get("ok"):raise ValueError(reply.get("message","Network request rejected"))

def network_state():
    state=json.loads(NETWORK_STATE.read_text())
    if not 0<=time.time()-state["updated"]<15:raise ValueError("Network worker status is stale")
    return state

SESSION_PAGE="/ui?section=Monitor&group=Traffic+Statistics&page=Session+Monitor"
SESSION_API="/api/v1/firewall/sessions"

def session_snapshot():
    try:
        if __package__:
            from networking.cardinal_sessions import ACTION, MAX_REPLY, validate_snapshot
        else:
            from cardinal_sessions import ACTION, MAX_REPLY, validate_snapshot
        raw=json.dumps({"action":ACTION}).encode()
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(2)
            conn.connect("/run/cardinal-interface/control.sock")
            conn.sendall(struct.pack("!I",len(raw))+raw)
            with conn.makefile("rb") as f:line=f.readline(MAX_REPLY+1)
        if len(line)>MAX_REPLY or not line.endswith(b"\n"):raise ValueError("Invalid snapshot length")
        reply=json.loads(line)
        if type(reply) is not dict or set(reply)!={"ok","snapshot"} or reply["ok"] is not True:
            raise ValueError("Snapshot unavailable")
        return validate_snapshot(reply["snapshot"])
    except (ImportError,OSError,ValueError,TypeError):
        return {"schema":1,"state":"unavailable","scope":"confirmed-lan-dmz",
                "rows":[],"truncated":False,"sampled_at":None}

def session_panel(snapshot):
    escape=lambda v:html.escape(str(v),quote=True)
    description=('<section class="panel"><h2>Session Monitor</h2>'
                 '<p>Read-only IPv4 TCP/UDP connection tracking for confirmed LAN and DMZ segments. '
                 'Outside endpoints are hidden; this snapshot has no policy verdict and does not prove forwarding.</p>')
    if snapshot["state"]!="ok":
        message=("No active forwarding path with a confirmed LAN or DMZ segment."
                 if snapshot["state"]=="disabled" else "Session snapshot is currently unavailable.")
        return description+'<p class="muted">'+message+'</p></section>'
    def endpoint(end):
        return escape(f'{end["address"]}:{end["port"]}') if end else 'Hidden'
    def direction(pair):
        return endpoint(pair["source"])+' &rarr; '+endpoint(pair["destination"])
    items=''.join('<tr><td>'+escape(row["protocol"].upper())+'</td><td>'+escape(row["state"])
                  +'</td><td>'+direction(row["original"])+'</td><td>'+direction(row["reply"])
                  +'</td><td>'+escape(row["timeout_seconds"])+'</td></tr>' for row in snapshot["rows"])
    stamp=time.strftime("%Y-%m-%d %H:%M:%S UTC",time.gmtime(snapshot["sampled_at"]))
    summary=escape(f'{len(snapshot["rows"])} shown · snapshot at {stamp}.')+' '
    if snapshot["truncated"]:summary+='Limit reached; this is a partial snapshot. '
    if not items:summary+='No matching tracked connections in the observed data. '
    return (description+'<p>'+summary+'<a href="'+escape(SESSION_API)+'">Snapshot JSON</a></p>'
            '<table><thead><tr><th>Protocol</th><th>Tracked state</th><th>Original</th>'
            '<th>Reply</th><th>Expires in (s)</th></tr></thead><tbody>'+items+'</tbody></table></section>')

def network_panel(csrf):
    e=lambda v:html.escape(str(v),quote=True)
    try:state=network_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Runtime Interface Management</h2><p>Worker unavailable. Install the v0.1.17-dev ISO and verify management setup.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    managed={x["name"]:x for x in state["committed"]}
    saved={x["name"]:x for x in state.get("saved",[])}
    pending=state["pending"]
    rows=[];options=[]
    for i,x in enumerate(state["inventory"],1):
        n=x["name"];cfg=managed.get(n)
        role="Management (protected)" if x["protected"] else cfg["role"] if cfg else "Unassigned"
        if pending and pending["config"]["name"]==n:role=pending["config"]["role"]+" (trial)"
        if not x["protected"] and x["physical"] and not x["up"] and not x["addresses"] and not cfg and n not in saved:
            options.append(f'<option value="{e(n+"|"+x["mac"])}">{e(n+" / "+x["mac"])}</option>')
        release=form("release",f'<input type="hidden" name="name" value="{e(n)}">',"Release") if cfg and not pending and not x["protected"] else ""
        port=("P"+str(x["port"])) if x.get("port") else ("VLAN" if not x["physical"] else "-")
        rows.append(f'<tr><td>{e(port)}</td><td>{e(n)}</td><td>{e(x["mac"])}</td><td>{e(role)}</td><td>{e("Up" if x["up"] else "Down")} / {e("Carrier" if x["carrier"] else "No carrier")}</td><td>{e(", ".join(x["addresses"]) or "-")}</td><td>{e(x["mtu"])}</td><td>{release}</td></tr>')
    for n,cfg in saved.items():
        if n in managed:continue
        release=form("release",f'<input type="hidden" name="name" value="{e(n)}">',"Remove saved config") if not pending else ""
        rows.append(f'<tr><td>-</td><td>{e(n)}</td><td>{e(cfg["mac"])}</td><td>{e(cfg["role"])}</td><td>Saved / not restored</td><td>{e(cfg["address"])}</td><td>{e(cfg["mtu"])}</td><td>{release}</td></tr>')
    action=""
    if pending:
        cfg=pending["config"]
        action='<p>Trial: '+e(cfg["name"]+" "+cfg["address"])+'; remaining '+e(pending["seconds"])+' seconds at last refresh.</p>'+form("commit","","Confirm and save")+form("rollback","","Rollback now")
    elif options:
        action=form("apply",'<label>NIC <select name="nic">'+''.join(options)+'</select></label><label>Role <select name="role"><option>LAN</option><option>WAN</option><option>DMZ</option><option>OPT</option></select></label><label>Static IPv4/prefix <input name="address" placeholder="192.0.2.1/24" maxlength="32" required></label><label>MTU <input name="mtu" type="number" min="1280" max="9000" value="1500" required></label>',"Apply trial (90 seconds)")
    else:action='<p>No eligible unused Ethernet port detected. Add a second NIC in the lab and leave it down/unconfigured.</p>'
    if not pending:
        parents=[c for c in state["committed"] if "vlan_id" not in c]
        if parents:
            parentopts="".join(f'<option value="{e(c["name"]+"|"+c["mac"])}">{e(c["name"])}</option>' for c in parents)
            action+='<h3>Add 802.1Q VLAN</h3>'+form("vlan",'<label>Parent <select name="nic">'+parentopts+'</select></label><label>VLAN ID <input name="vid" type="number" min="1" max="4094" required></label><label>Role <select name="role"><option>LAN</option><option>WAN</option><option>DMZ</option><option>OPT</option></select></label><label>IPv4/prefix <input name="address" placeholder="198.51.100.1/24" maxlength="32" required></label><label>MTU <input name="mtu" type="number" min="1280" max="9000" value="1500" required></label>',"Apply VLAN trial (90 seconds)")
        if any(n not in managed for n in saved):action+=form("retry","","Retry saved interfaces")
    return '<section class="panel"><h2>Runtime Interface Management</h2><p>'+e(state["message"])+'</p><p><a href="'+e(NETWORK_PAGE)+'">Refresh runtime status</a></p><p>Confirmed settings are restored at boot on installed systems; live storage is volatile. Port numbers are saved by MAC; NIC name and MAC must match at boot. Roles are labels only. DHCP, routing and security policy are separate services. Management NIC cannot be changed here.</p><table><thead><tr><th>Port</th><th>NIC</th><th>MAC</th><th>Role</th><th>Link</th><th>Address</th><th>MTU</th><th>Action</th></tr></thead><tbody>'+(''.join(rows) or '<tr><td colspan="8">Inventory unavailable</td></tr>')+'</tbody></table>'+action+'</section>'


DHCP_STATE=Path("/run/cardinal-interface/dhcp-status.json")
DHCP_MONITOR="/ui?section=Monitor&group=Network+Status&page=DHCP+Table&tab=DHCP+Table"

def dhcp_state():
    s=json.loads(DHCP_STATE.read_text())
    if not 0<=time.time()-s["updated"]<30:raise ValueError("DHCP status stale")
    return s

def dhcp_panel(csrf,monitor=False):
    e=lambda v:html.escape(str(v),quote=True)
    try:s=dhcp_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>DHCPv4</h2><p>DHCP worker unavailable.</p></section>'
    if monitor:
        rows="".join(f'<tr><td>{e(r["interface"])}</td><td>{e(r["address"])}</td><td>{e(r["mac"])}</td><td>{e(time.strftime("%Y-%m-%d %H:%M:%S UTC",time.gmtime(r["expires"])))}</td></tr>' for r in s["leases"])
        return '<section class="panel"><h2>DHCP Table</h2><p>'+e(s["message"])+'</p><p>Unexpired leases from Kea CSV; maximum 4096 entries. Process status does not verify client connectivity.</p><a href="'+e(DHCP_MONITOR)+'">Refresh</a><table><thead><tr><th>Interface</th><th>IPv4</th><th>MAC</th><th>Expires</th></tr></thead><tbody>'+(rows or '<tr><td colspan="4">No active leases reported</td></tr>')+'</tbody></table></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/dhcp-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    def hidden(name,value):return f'<input type="hidden" name="{name}" value="{e(value)}">'
    def field(name,label,value="",extra=""):
        return f'<label>{e(label)} <input name="{name}" value="{e(value)}" {extra}></label>'
    def fields(p):
        return field("start","Pool start",p.get("start",""),"required")+field("end","Pool end",p.get("end",""),"required")+field("lease","Lease seconds",p.get("lease",3600),'type="number" min="60" max="604800" required')+field("dns","DNS (comma separated)",", ".join(p.get("dns",[])))
    out='<section class="panel"><h2>DHCP Server (IPv4)</h2><p>'+e(s["message"])+'</p><p>Kea process: '+("running" if s["running"] else "stopped")+'</p><p>Enable only on isolated lab networks without another DHCP server. Gateway advertisement is optional and does not enable forwarding. Configure routing and security policy before use. Pool changes restart Kea. Remove a pool before releasing its interface.</p><p><a href="'+e(DHCP_MONITOR)+'">DHCP Lease Monitor</a></p>'
    saved={p["name"] for p in s["pools"]}
    for p in s["pools"]:
        name=p["name"]
        out+='<h3>'+e(name)+" / "+e(p["identity"]["address"])+'</h3><p>'+("Configured process active" if name in s["active"] else "Saved / inactive")+'</p>'+form("save",hidden("name",name)+fields(p),"Save pool")+form("remove",hidden("name",name),"Remove pool")
        gateway=name in s.get("routers",[])
        out+='<p>Advertise this interface as default gateway: '+("Yes" if gateway else "No")+'</p>'+form("router",hidden("name",name)+hidden("enabled","no" if gateway else "yes"),"Disable gateway option" if gateway else "Advertise gateway")
        out+='<h4>MAC Reservations (outside dynamic pool)</h4>'
        for mac,a in sorted(p["reservations"].items()):
            out+='<div>'+e(mac)+" → "+e(a)+form("unreserve",hidden("name",name)+hidden("mac",mac),"Remove reservation")+'</div>'
        out+=form("reserve",hidden("name",name)+field("mac","Client MAC","","required")+field("address","Reserved IPv4","","required"),"Save reservation")
    try:
        n=network_state()
        eligible=[c for c in n["committed"] if c["role"] in ("LAN","DMZ") and c["name"] not in saved]
    except (OSError,ValueError,KeyError,TypeError):eligible=[]
    if eligible:
        opts="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["address"])}</option>' for c in eligible)
        out+='<h3>Add DHCP pool</h3>'+form("save",'<label>Confirmed interface <select name="name">'+opts+'</select></label>'+fields({}),"Enable DHCP pool")
    else:out+='<p>No additional confirmed LAN/DMZ ports available.</p>'
    return out+form("retry","","Retry saved DHCP configuration")+'</section>'


ROUTING_PAGE="/ui?section=Configuration&group=Network&page=Routing&tab=Static+Route"
ROUTING_STATE=Path("/run/cardinal-interface/routing-status.json")

WAN_STATE=Path("/run/cardinal-interface/wan-status.json")
def wan_summary():
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(WAN_STATE.read_text())
        if not 0<=time.time()-s["updated"]<20:raise ValueError("Stale status")
        d=s.get("dynamic",{});u=s.get("uplink",{});ds=s.get("dns",{})
        lease=d.get("lease") or {}
        rows=[("WAN interface",(d.get("saved") or {}).get("name","-")),("Leased IPv4",lease.get("address","-")),("Dynamic forwarding","Active" if u.get("active") else "Inactive"),("DNS listener","Active" if ds.get("active") else "Inactive")]
        for direction in ("rx","tx"):
            counters=d.get("counters",{}).get(direction,{})
            if "bytes" in counters:rows.append((direction.upper()+" bytes",counters["bytes"]))
        r=ds.get("probe")
        rows.append(("Last gateway check",("Reply" if r["reachable"] else "No reply") if r else "Not checked"))
        return '<section class="panel"><h2>Dynamic WAN Status</h2><table><tbody>'+''.join('<tr><th>'+e(k)+'</th><td>'+e(v)+'</td></tr>' for k,v in rows)+'</tbody></table><a href="'+e(ROUTING_PAGE)+'">WAN configuration</a></section>'
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Dynamic WAN Status</h2><p>Worker unavailable.</p></section>'

def wan_panel(csrf):
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(WAN_STATE.read_text());n=network_state()
        if not 0<=time.time()-s["updated"]<20 or s["saved"] is not None and not isinstance(s["saved"],dict):raise ValueError("Invalid WAN status")
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>WAN Policy Routing</h2><p>WAN worker unavailable.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/wan-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    out='<section class="panel"><h2>WAN Policy Routing (IPv4)</h2><p>'+e(s["message"])+'</p><p>Separate table 4223 for traffic entering one selected LAN/DMZ interface. More-specific main routes remain in effect. Management-originated traffic keeps the main table. Gateway ICMP and DHCP offer diagnostics are available; no Internet reachability proof. Disable forwarding before changes.</p>'
    c=s["saved"]
    if c:
        out+='<p>LAN/DMZ: '+e(c["lan"]["name"])+' · WAN: '+e(c["wan"]["name"])+' · Gateway: '+e(c["gateway"])+' · '+("Active" if s["active"] else "Inactive")+'</p>'+form("retry","","Retry saved WAN policy")+form("remove","","Remove WAN policy")
        d=s.get("diagnostic",{})
        if d.get("identity") not in (None,c):d={}
        out+='<h3>WAN Diagnostics</h3><p>'+e(d.get("message","No diagnostic performed"))+'</p>'
        if not d.get("running"):
            out+=form("probe","","Check upstream gateway")+form("discover","","Discover DHCP offer (read-only)")
        r=d.get("result")
        if r:
            if d.get("kind")=="wan-probe":out+='<p>Gateway '+e(r["gateway"])+': '+("ICMP reply" if r["reachable"] else "No ICMP reply")+'</p>'
            else:
                out+='<p>Offered IPv4: '+e(r["address"])+'; routers: '+e(", ".join(r["routers"]) or "-")+'; DNS: '+e(", ".join(r["dns"]) or "-")+'; server: '+e(", ".join(r["server"]) or "-")+'; lease seconds: '+e(r["lease"])+'</p><p>Offer only. No lease acquired or settings applied.</p>'
        out+='<p><a href="'+e(ROUTING_PAGE)+'">Refresh diagnostic status</a></p>'
    elif not n["pending"]:
        lan="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["address"])}</option>' for c in n["committed"] if c["role"] in ("LAN","DMZ"))
        wan="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["address"])}</option>' for c in n["committed"] if c["role"]=="WAN")
        if lan and wan:out+=form("save",'<label>LAN/DMZ <select name="lan">'+lan+'</select></label><label>Static WAN <select name="wan">'+wan+'</select></label><label>Upstream gateway <input name="gateway" required></label>',"Save WAN policy")
        else:out+='<p>Confirm a LAN/DMZ and static WAN first.</p>'
    d=s.get("dynamic",{})
    out+='<h3>Dynamic WAN Interface (DHCP)</h3><p>'+e(d.get("message","Unavailable"))+'</p><p>Uses a free physical port and applies a validated IPv4 lease. Management default route and DNS stay unchanged. Remove static WAN policy and disable static forwarding before use.</p>'
    def dynamic_form(op,content,label):
        return f'<form method="post" action="/network/dynamic-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    if d.get("saved"):
        out+='<p>Interface: '+e(d["saved"]["name"])+' / '+e(d["saved"]["mac"])+'</p>'
        lease=d.get("lease")
        if lease:
            out+='<p>IPv4: '+e(lease["address"])+'; gateway offered: '+e(", ".join(lease["routers"]) or "-")+'; DNS offered: '+e(", ".join(lease["dns"]) or "-")+'; remaining lease seconds: '+e(lease["remaining"])+'</p>'
        out+=dynamic_form("reconnect","","Reconnect DHCP client")+dynamic_form("remove","","Remove dynamic WAN")
        u=s.get("uplink",{})
        out+='<h3>Dynamic Outbound Uplink</h3><p>'+e(u.get("message","Not configured"))+'</p><p>Explicit opt-in allows outbound IPv4 from the selected LAN/DMZ subnet to the leased WAN, with stateful replies and masquerade. No unsolicited inbound traffic or port forwarding. DNS forwarding can be configured separately below.</p>'
        def uplink_form(op,content,label):
            return f'<form method="post" action="/network/uplink-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
        if u.get("saved"):
            out+='<p>LAN: '+e(u["saved"]["lan"]["name"])+'; gateway: '+e(u.get("gateway") or "-")+'; '+("Active" if u["active"] else "Inactive")+'</p>'
            out+=uplink_form("disable","","Disable dynamic forwarding")+uplink_form("retry","","Retry dynamic uplink")
        elif not c and not n["pending"]:
            opts="".join(f'<option value="{e(x["name"])}">{e(x["name"]+" / "+x["address"])}</option>' for x in n["committed"] if x["role"] in ("LAN","DMZ"))
            if opts:out+=uplink_form("enable",'<label>Confirmed LAN/DMZ <select name="lan">'+opts+'</select></label>',"Enable outbound IPv4 and masquerade")

    elif not c and not n["pending"]:
        opts="".join(f'<option value="{e(x["name"]+"|"+x["mac"])}">{e(x["name"]+" / "+x["mac"])}</option>' for x in n.get("inventory",[]) if x.get("physical") and not x.get("protected") and not x.get("up") and not x.get("addresses") and x["name"] not in {i["name"] for i in n.get("saved",[])})
        if opts:out+=dynamic_form("save",'<label>Unused physical port <select name="nic">'+opts+'</select></label>',"Enable DHCP WAN preview")
    if d.get("saved"):
        ds=s.get("dns",{})
        out+='<h3>DNS Forwarding and Connectivity</h3><p>'+e(ds.get("message","Unavailable"))+'</p><p>Only on-link IPv4 WAN DNS servers are supported. LAN-only UDP/TCP port 53. Configure the LAN DHCP pool to advertise the LAN router address as DNS before enabling dynamic WAN, or set clients manually. No cache or DNSSEC validation in CARDINAL.</p>'
        def dns_form(op,content,label):
            return f'<form method="post" action="/network/dns-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
        if ds.get("saved"):
            out+='<p>Saved mode: '+e(ds["saved"]["mode"])+'; listener: '+e(ds.get("listen") or "-")+'; upstream: '+e(", ".join(ds.get("servers",[])) or "-")+'</p>'+dns_form("disable","","Disable DNS forwarding")
        if s.get("uplink",{}).get("saved"):
            out+=dns_form("save",'<label>DNS source <select name="mode"><option value="auto">WAN DHCP</option><option value="static">Manual on-link servers</option></select></label><label>Manual DNS IPv4 (comma separated) <input name="servers"></label>',"Save DNS forwarding")
        if s.get("uplink",{}).get("active"):
            if not ds.get("probe_running"):out+=dns_form("probe","","Check WAN gateway")
            else:out+='<p>Gateway probe running</p>'
            r=ds.get("probe")
            if r:out+='<p>Gateway '+e(r["gateway"])+': '+("ICMP reply" if r["reachable"] else "No ICMP reply")+' · '+e(time.strftime("%Y-%m-%d %H:%M:%S UTC",time.gmtime(r["at"])))+'</p>'
            out+='<p>Gateway response and DNS listener status do not prove Internet reachability.</p>'
    out+='<p><a href="'+e(ROUTING_PAGE)+'">Refresh WAN status</a></p>'
    return out+'</section>'

def routing_panel(csrf):
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(ROUTING_STATE.read_text())
        if not 0<=time.time()-s["updated"]<30:raise ValueError("Stale status")
        n=network_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Static Route Management</h2><p>Routing worker unavailable.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/route-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    rows=[]
    for r in s["saved"]:
        dst=r["destination"]
        status="Active" if dst in s["active"] else s["errors"].get(dst,"Inactive")
        remove=form("remove",f'<input type="hidden" name="destination" value="{e(dst)}">',"Remove")
        rows.append(f'<tr><td>{e(dst)}</td><td>{e(r["gateway"])}</td><td>{e(r["identity"]["name"])}</td><td>{e(r["metric"])}</td><td>{e(status)}</td><td>{remove}</td></tr>')
    out='<section class="panel"><h2>Static Route Management (IPv4)</h2><p>'+e(s["message"])+'</p><p>Routes are used by the kernel; forwarding is independently controlled under Security Policy. Existing routes and management networks are protected. Default route requires a confirmed WAN, uses fallback metric 42700, and never replaces an existing default.</p><a href="'+e(ROUTING_PAGE)+'">Refresh</a><table><thead><tr><th>Destination</th><th>Gateway</th><th>Interface</th><th>Metric</th><th>Status</th><th>Action</th></tr></thead><tbody>'+(''.join(rows) or '<tr><td colspan="6">No saved static routes</td></tr>')+'</tbody></table>'
    if not n["pending"]:
        opts="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["role"]+" / "+c["address"])}</option>' for c in n["committed"])
        if opts:
            out+='<h3>Add route</h3>'+form("add",'<label>Interface <select name="name">'+opts+'</select></label><label>Destination CIDR <input name="destination" placeholder="198.51.100.0/24" maxlength="32" required></label><label>Next hop <input name="gateway" placeholder="192.0.2.254" maxlength="15" required></label><label>Metric <input name="metric" type="number" min="1" max="42700" value="100" required></label>',"Add and save")
            out+='<p>For WAN fallback use destination 0.0.0.0/0 and metric 42700. Other routes: metric 1–4096.</p>'
        else:out+='<p>Confirm an Ethernet or VLAN interface first.</p>'
        out+=form("retry","","Retry saved routes")
    else:out+='<p>Finish the interface trial before changing routes.</p>'
    out+='</section><section class="panel"><h2>Kernel IPv4 Routing Table</h2><p>Observed routes from all tables; maximum 512 rows.</p><table><thead><tr><th>Destination</th><th>Gateway</th><th>Device</th><th>Metric</th><th>Protocol</th><th>Table</th></tr></thead><tbody>'
    out+="".join('<tr>'+''.join('<td>'+e(r.get(k,default))+'</td>' for k,default in (("dst","default"),("gateway","-"),("dev","-"),("metric",0),("protocol","-"),("table","main")))+'</tr>' for r in s["observed"])
    return out+'</tbody></table></section>'+wan_panel(csrf)


FIREWALL_PAGE="/ui?section=Configuration&group=Security+Policy&page=Policy+Control&tab=Policy"
FIREWALL_STATE=Path("/run/cardinal-interface/firewall-status.json")
ZONE_PAGE="/ui?section=Configuration&group=Object&page=Zone&tab=Zone"
def zone_panel(csrf,policy=False):
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(FIREWALL_STATE.read_text())
        if not 0<=time.time()-s["updated"]<20:raise ValueError("Stale status")
        z=s["zones"];groups=z["groups"];custom=z["custom"];n=network_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Network Zones</h2><p>Zone worker unavailable.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/zone-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    def hidden(k,v):return f'<input type="hidden" name="{k}" value="{e(v)}">'
    disabled=s["enabled"] or s["active"] or s.get("dynamic_uplink_active") or n["pending"]
    if policy:
        out='<section class="panel"><h2>Zone Rule Expansion</h2><p>Creates explicit static interface rules from current zone members. Rules are appended, not linked to future membership changes. Review rules before enabling. No dynamic WAN or same-zone expansion.</p>'
        eligible=[k for k,items in groups.items() if items and all(m["valid"] and not m["dynamic"] for m in items)]
        opts="".join(f'<option value="{e(k)}">{e(k)}</option>' for k in eligible)
        if disabled or len(eligible)<2:return out+'<p>Disable forwarding and confirm two populated static zones first.</p></section>'
        fields='<label>From zone <select name="source">'+opts+'</select></label><label>To zone <select name="destination">'+opts+'</select></label><label>Source IPv4 CIDR <input name="src" value="0.0.0.0/0" required></label><label>Destination IPv4 CIDR <input name="dst" value="0.0.0.0/0" required></label><label>Protocol <select name="protocol"><option>any</option><option>tcp</option><option>udp</option><option>icmp</option></select></label><label>Destination port/range <input name="port"></label><label>Action <select name="verdict"><option>deny</option><option>allow</option><option>reject</option></select></label><label>Log <select name="log"><option value="no">No</option><option value="yes">Yes</option></select></label>'
        return out+form("rule-add",fields,"Append interface rules")+'</section>'
    out='<section class="panel"><h2>Network Zones</h2><p>Standard zones follow confirmed interface roles. A custom zone overrides logical membership, not the role, IP, routing or firewall. No bridging or automatic access grants. Disable forwarding before editing.</p>'
    for zone,members in groups.items():
        out+='<h3>'+e(zone)+' ('+("Custom" if zone in custom else "Standard")+')</h3>'
        if not members:out+='<p>No members</p>'
        for m in members:
            c=m["config"]
            out+='<div>'+e(c["name"])+' / '+e(c.get("address","DHCP"))+' / '+e(c["role"])+(" - dynamic" if m["dynamic"] else "")+(" - confirmed" if m["valid"] else " - inactive or changed")
            if zone in custom and not disabled:out+=form("unassign",hidden("zone",zone)+hidden("name",c["name"]),"Unassign")
            out+='</div>'
        if zone in custom and not members and not disabled:out+=form("remove",hidden("zone",zone),"Remove empty zone")
    if not disabled:
        out+=form("add",'<label>Custom zone name <input name="zone" maxlength="31" required></label>',"Add zone")
        candidates=[m["config"] for k,items in groups.items() if k not in custom for m in items if m["valid"] and not m["dynamic"]]
        if custom and candidates:
            opts="".join(f'<option value="{e(k)}">{e(k)}</option>' for k in custom)
            ports="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["role"])}</option>' for c in candidates)
            out+=form("assign",'<label>Custom zone <select name="zone">'+opts+'</select></label><label>Interface <select name="name">'+ports+'</select></label>',"Assign interface")
    return out+'<p><a href="'+e(FIREWALL_PAGE)+'">Security Policy</a></p></section>'

OBJECT_PAGE="/ui?section=Configuration&group=Object&page=Address&tab=Address"
def policy_object_panel(csrf,mode):
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(FIREWALL_STATE.read_text())
        if not 0<=time.time()-s["updated"]<20:raise ValueError("Stale status")
        objects=s["objects"];n=network_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Policy Objects</h2><p>Object worker unavailable.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/object-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    def options(items):return "".join(f'<option value="{e(k)}">{e(k)}</option>' for k in items)
    disabled=s["enabled"] or s["active"] or s.get("dynamic_uplink_active") or n["pending"]
    kinds={"Address":("host","subnet","range"),"Address Group":("address-group",),"Service":("tcp","udp"),"Service Group":("service-group",)}
    if mode=="Policy":
        out='<section class="panel"><h2>Object-based IPv4 policy</h2><p>Append concrete rules from named objects. Each expanded rule has its own counter. Object edits are blocked while referenced. Maximum 32 total rules. Review before enabling forwarding.</p>'
        if disabled or len(n["committed"])<2:return out+'<p>Disable forwarding and confirm two static data interfaces first.</p></section>'
        ports=options(c["name"] for c in n["committed"])
        addr=options(["any"]+[k for k,o in sorted(objects.items()) if o["kind"] in ("host","subnet","range","address-group")])
        svc=options(["any"]+[k for k,o in sorted(objects.items()) if o["kind"] in ("tcp","udp","service-group")])
        fields='<label>From <select name="source">'+ports+'</select></label><label>To <select name="destination">'+ports+'</select></label><label>Source object <select name="src">'+addr+'</select></label><label>Destination object <select name="dst">'+addr+'</select></label><label>Service <select name="service">'+svc+'</select></label><label>Action <select name="verdict"><option>deny</option><option>allow</option><option>reject</option></select></label><label>Log <select name="log"><option>no</option><option>yes</option></select></label>'
        return out+form("rule-add",fields,"Append object rules")+'</section>'
    allowed=kinds[mode]
    out='<section class="panel"><h2>Runtime '+e(mode)+'</h2><p>Independent of imported Zyxel drafts. Create or edit unused objects; names are unique. Disable forwarding before changes.</p><table><thead><tr><th>Name</th><th>Type</th><th>Value</th><th>Action</th></tr></thead><tbody>'
    for name,o in sorted(objects.items()):
        if o["kind"] not in allowed:continue
        refs=any(name in r.get("objects",{}).values() for r in s["rules"]) or any(g["kind"].endswith("-group") and name in g["value"].split(",") for g in objects.values())
        action="Referenced" if refs else "Read only" if disabled else form("remove",f'<input type="hidden" name="name" value="{e(name)}">',"Remove")
        out+='<tr>'+''.join('<td>'+e(v)+'</td>' for v in (name,o["kind"],o["value"]))+'<td>'+action+'</td></tr>'
    out+='</tbody></table>'
    if not disabled:
        hint={"Address":"Host: 192.0.2.10; subnet: 192.0.2.0/24; range: 192.0.2.10-192.0.2.20","Service":"Destination port or range, e.g. 443 or 8000-8100","Address Group":"Comma-separated host, subnet or range names","Service Group":"Comma-separated TCP or UDP object names"}[mode]
        if mode.endswith("Group"):
            members=[k for k,o in sorted(objects.items()) if o["kind"] in (("host","subnet","range") if mode=="Address Group" else ("tcp","udp"))]
            out+='<p>Available members: '+e(", ".join(members) or "None")+'</p>'
        out+='<p>'+e(hint)+'</p>'+form("save",'<label>Name <input name="name" maxlength="31" required></label><label>Type <select name="kind">'+options(allowed)+'</select></label><label>Value <input name="value" maxlength="1024" required></label>',"Save object")
    return out+'</section>'


def firewall_panel(csrf):
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(FIREWALL_STATE.read_text())
        if not 0<=time.time()-s["updated"]<20:raise ValueError("Stale status")
        n=network_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>Security Policy</h2><p>Firewall worker unavailable.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/fw-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    def select(name,choices,value):
        options="".join(f'<option value="{e(key)}"{" selected" if key==value else ""}>{e(label)}</option>' for key,label in choices)
        return f'<select name="{e(name)}">{options}</select>'
    ports=[(c["name"],c["role"]+" / "+c["name"]) for c in n["committed"]]
    def editor(rule=None):
        rule=rule or {}
        tracked="objects" in rule
        def value(k):
            return rule.get(k,"0.0.0.0/0" if k in ("src","dst") else "")
        def selector(k,label,choices):
            v=rule[k]["name"] if k in ("source","destination") and k in rule else value(k)
            return f'<input type="hidden" name="{k}" value="{e(v)}">' if tracked else f'<label>{label} '+select(k,choices,v)+'</label>'
        def entry(k,label,required=False):
            v=e(value(k))
            return f'<input type="hidden" name="{k}" value="{v}">' if tracked else f'<label>{label} <input name="{k}" value="{v}"{" required" if required else ""}></label>'
        controls=selector("source","From",ports)+selector("destination","To",ports)
        controls+=entry("src","Source IPv4 CIDR",True)+entry("dst","Destination IPv4 CIDR",True)
        controls+=selector("protocol","Protocol",[(x,x) for x in ("any","tcp","udp","icmp")])
        controls+=entry("port","Destination port/range (TCP/UDP only)")
        controls+=f'<label>Action {select("verdict",[(x,x) for x in ("deny","allow","reject")],value("verdict"))}</label>'
        controls+=f'<label>Log {select("log",[("no","No"),("yes","Yes")],"yes" if rule.get("log") else "no")}</label>'
        if tracked:controls='<p>Object-derived selectors are fixed. Recreate the object rule to change them.</p>'+controls
        return controls
    editable=len(ports)>=2 and not n["pending"]
    rows=[]
    for i,r in enumerate(s["rules"],1):
        field=f'<input type="hidden" name="id" value="{e(r["id"])}">'
        on=r.get("enabled",True)
        c=s["counters"].get(r["id"],{})
        actions=form("remove",field,"Remove")
        if i>1:actions+=form("up",field,"Move up")
        if i<len(s["rules"]):actions+=form("down",field,"Move down")
        if editable:
            actions+=form("rule-disable" if on else "rule-enable",field,"Disable rule" if on else "Enable rule")
            actions+=form("clone",field,"Clone disabled")
            if all(any(cfg==r[k] for cfg in n["committed"]) for k in ("source","destination")):
                actions+='<details><summary>Edit rule</summary>'+form("edit",field+editor(r),"Save rule")+'</details>'
        vals=[i,"Enabled" if on else "Disabled",r["source"]["role"]+" / "+r["source"]["name"],r["destination"]["role"]+" / "+r["destination"]["name"],r["src"]+(" ("+r["objects"]["src"]+")" if "objects" in r else ""),r["dst"]+(" ("+r["objects"]["dst"]+")" if "objects" in r else ""),r["protocol"]+" "+r["port"]+(" ("+r["objects"]["service"]+")" if "objects" in r else ""),r["verdict"],"Yes" if r["log"] else "No",c.get("packets","-") if on else "-"]
        rows.append("<tr>"+''.join("<td>"+e(v)+"</td>" for v in vals)+"<td>"+actions+"</td></tr>")
    out='<section class="panel"><h2>IPv4 Security Policy — Forwarding</h2><p>'+e(s["message"])+'</p><p>Forwarding: '+("Active" if s["active"] else "Disabled")+'; saved intent: '+("Enabled" if s["enabled"] else "Disabled")+'. Default deny. Disabled rules do not match traffic. Clones are disabled until reviewed and enabled. If a change would remove the last enabled allow rule or a required NAT allow, disable forwarding first. Established/related traffic for still-allowed interface pairs precedes user rules; existing sessions can survive edits or rule changes. Local input/output, IPv6 and NAT are not managed here. Dynamic outbound uplink is managed separately under Routing / Static Route. Use only in an isolated lab.</p><p><a href="'+e(FIREWALL_PAGE)+'">Refresh counters</a> · Counters reset on policy reload; logs are rate limited in kernel journal.</p>'
    if s.get("dynamic_uplink_active"):
        out+='<p>Dynamic outbound forwarding is ACTIVE. Use WAN Policy Routing to configure it; static rules below are inactive.</p>'+form("disable","","Disable dynamic forwarding")
        return out+'</section>'
    out+=form("disable" if s["active"] or s["enabled"] else "enable","","Disable forwarding" if s["active"] or s["enabled"] else "Enable IPv4 forwarding")
    if s["enabled"] and not s["active"]:out+=form("retry","","Retry saved policy")
    out+='<table><thead><tr><th>#</th><th>Rule state</th><th>From zone / port</th><th>To zone / port</th><th>Source CIDR</th><th>Destination CIDR</th><th>Service</th><th>Action</th><th>Log</th><th>Packets</th><th>Actions</th></tr></thead><tbody>'+(''.join(rows) or '<tr><td colspan="11">No rules; default deny</td></tr>')+'</tbody></table>'
    if editable:
        out+='<h3>Add rule</h3>'+form("add",editor(),"Add rule")
    else:out+='<p>Confirm two separate data interfaces before creating or editing a rule.</p>'
    return out+'</section>'


NAT_PAGE="/ui?section=Configuration&group=Network&page=NAT&tab=NAT"
NAT_STATE=Path("/run/cardinal-interface/nat-status.json")
def nat_panel(csrf):
    e=lambda v:html.escape(str(v),quote=True)
    try:
        s=json.loads(NAT_STATE.read_text())
        if not 0<=time.time()-s["updated"]<20:raise ValueError("Stale status")
        n=network_state()
    except (OSError,ValueError,TypeError,KeyError):
        return '<section class="panel"><h2>IPv4 NAT</h2><p>NAT worker unavailable.</p></section>'
    token=f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    def form(op,content,label):
        return f'<form method="post" action="/network/nat-{op}">{token}{content}<button type="submit">{e(label)}</button></form>'
    rows=[]
    for r in s["rules"]:
        mode=r["mode"];c=s["counters"].get(r["id"],{})
        mapping=f'{r["protocol"]} {r["external"]} → {r["target"]}:{r["internal"]}' if mode=="dnat" else r["wan"]["address"].split("/")[0] if mode=="snat" else "WAN address (dynamic)"
        vals=[mode,r["lan"]["name"],r["wan"]["name"],r["network"],mapping,c.get("packets","-")]
        rows.append("<tr>"+''.join("<td>"+e(v)+"</td>" for v in vals)+"<td>"+form("remove",f'<input type="hidden" name="id" value="{e(r["id"])}">',"Remove")+"</td></tr>")
    out='<section class="panel"><h2>Runtime IPv4 NAT</h2><p>State: '+("Active with firewall" if s["active"] else "Saved / inactive")+'</p><p>Disable forwarding before editing NAT. Each rule requires an explicit matching firewall allow; rule order can still deny traffic. NAT does not change routing or open local management services. Translation counters count initial tracked packets, not every packet.</p><p><a href="'+e(FIREWALL_PAGE)+'">Security Policy</a> · <a href="'+e(NAT_PAGE)+'">Refresh</a></p><table><thead><tr><th>Mode</th><th>LAN/DMZ</th><th>WAN</th><th>Source CIDR</th><th>Translation</th><th>Packets</th><th>Action</th></tr></thead><tbody>'+(''.join(rows) or '<tr><td colspan="7">No NAT rules</td></tr>')+'</tbody></table>'
    lan="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["address"])}</option>' for c in n["committed"] if c["role"] in ("LAN","DMZ"))
    wan="".join(f'<option value="{e(c["name"])}">{e(c["name"]+" / "+c["address"])}</option>' for c in n["committed"] if c["role"]=="WAN")
    if lan and wan and not n["pending"] and not s.get("enabled",False):
        common='<label>LAN/DMZ <select name="lan">'+lan+'</select></label><label>WAN <select name="wan">'+wan+'</select></label>'
        out+='<h3>Source NAT</h3>'+form("add",common+'<label>Mode <select name="mode"><option>masquerade</option><option>snat</option></select></label><label>Internal source CIDR <input name="network" placeholder="192.0.2.0/24" required></label>',"Save source NAT")
        out+='<h3>Virtual Server / Port Forwarding</h3>'+form("add",common+'<input type="hidden" name="mode" value="dnat"><label>Allowed external source CIDR <input name="network" placeholder="198.51.100.0/24" required></label><label>Protocol <select name="protocol"><option>tcp</option><option>udp</option></select></label><label>External port <input name="external" type="number" min="1" max="65535" required></label><label>Internal host <input name="target" placeholder="192.0.2.20" required></label><label>Internal port <input name="internal" type="number" min="1" max="65535" required></label>',"Save virtual server")
    return out+'</section>'

class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        return ipaddress.IPv4Address(self.client_address[0]) in self.server.network and self.headers.get("Host")==f"{self.server.server_address[0]}:{PORT}"

    def respond(self,status,data="",cookie=None,location=None,kind="text/html; charset=utf-8"):
        payload=data.encode()
        self.send_response(status)
        headers={"Content-Type":kind,"Content-Length":str(len(payload)),
                 "Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                 "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                 "Referrer-Policy":"same-origin"}
        if cookie: headers["Set-Cookie"]=cookie
        if location: headers["Location"]=location
        for k,v in headers.items(): self.send_header(k,v)
        self.end_headers()
        if payload: self.wfile.write(payload)

    def login_page(self,error="",status=200):
        token=self.server.login_tokens.create()
        product="BASTION F 200" if profile_name()=="bastion-f200" else "CARDINAL CONTROL"
        self.respond(status,login.page(product,version_string(),error,token),
                     cookie=f"cardinal_login={token}; Secure; HttpOnly; SameSite=Strict; Path=/login; Max-Age=1800")

    def do_GET(self):
        if not self.allowed(): return self.respond(403,"Forbidden")
        token,session=self.server.sessions.get(self.headers.get("Cookie"))
        if self.path=="/login":
            if session: return self.respond(303,location="/")
            return self.login_page()
        if not session: return self.respond(303,location="/login")
        uptime=int(float(Path("/proc/uptime").read_text().split()[0]))
        args=(version_string(),platform.node(),self.server.server_address[0],self.server.interface,f"{uptime//3600}h {(uptime%3600)//60}m")
        profile=profile_name()
        if profile=="bastion-f200" and urlsplit(self.path).path=="/config/download":
            try:
                q=parse_qs(urlsplit(self.path).query,strict_parsing=True,max_num_fields=1)
                if set(q)!={"id"} or len(q["id"])!=1: raise ValueError()
                root=config_store()
                record,raw=config_item(root,config_index(root),q["id"][0])
                if not CONFIG_NAME.fullmatch(record["name"]): raise ValueError()
            except (OSError,ValueError,KeyError,TypeError): return self.respond(404,"Configuration unavailable")
            self.send_response(200)
            self.send_header("Content-Type","application/octet-stream")
            self.send_header("Content-Disposition",'attachment; filename="'+record["name"]+'"')
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers();self.wfile.write(raw);return
        if profile=="bastion-f200" and self.path=="/api/v1/config/draft":
            try: model=draft_current(config_store())
            except (OSError,ValueError,TypeError,KeyError): return self.respond(503,"Draft unavailable")
            return self.respond(200,json.dumps(model or {"schema":1,"state":"no-draft"}),kind="application/json")
        if profile=="bastion-f200" and self.path==SESSION_API:
            snapshot=session_snapshot()
            code=503 if snapshot["state"]=="unavailable" else 200
            return self.respond(code,json.dumps(snapshot),kind="application/json")
        if self.path=="/api/v1/status":
            return self.respond(200,json.dumps({"schema":1,"version":args[0],"profile":profile,"hostname":args[1],"management_ip":args[2],"interface":args[3],"uptime_seconds":uptime,"read_only":True}),kind="application/json")
        if profile=="bastion-f200":
            try: data=variant_page(self.path,*args)
            except ValueError: return self.respond(404,"Unknown page")
            except (OSError,ImportError): return self.respond(503,"Unavailable")
        elif profile=="foundation" and self.path=="/":
            data=page(*args)
        else: return self.respond(404,"Unknown page")
        logout=f'<form method="post" action="/logout"><input type="hidden" name="csrf" value="{session[1]}"><button type="submit">Logout (admin)</button></form>'
        data=data.replace("</header>",logout+"</header>",1)
        if profile=="bastion-f200" and "<!--CARDINAL_FIRMWARE-->" in data:
            data=data.replace("<!--CARDINAL_FIRMWARE-->",update_panel(args[0],session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_CONFIG-->" in data:
            data=data.replace("<!--CARDINAL_CONFIG-->",config_panel(session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_DHCP-->" in data:
            data=data.replace("<!--CARDINAL_DHCP-->",dhcp_panel(session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_SESSION_MONITOR-->" in data:
            data=data.replace("<!--CARDINAL_SESSION_MONITOR-->",session_panel(session_snapshot()),1)
        if profile=="bastion-f200" and "<!--CARDINAL_DHCP_MONITOR-->" in data:
            data=data.replace("<!--CARDINAL_DHCP_MONITOR-->",dhcp_panel(session[1],True),1)
        if profile=="bastion-f200" and "<!--CARDINAL_NAT-->" in data:
            data=data.replace("<!--CARDINAL_NAT-->",nat_panel(session[1]),1)
        if profile=="bastion-f200":
            for mode in ("Address","Address Group","Service","Service Group","Policy"):
                marker="<!--CARDINAL_OBJECT_"+mode.upper().replace(" ","_")+"-->"
                if marker in data:data=data.replace(marker,policy_object_panel(session[1],mode),1)
        if profile=="bastion-f200" and "<!--CARDINAL_ZONE-->" in data:
            data=data.replace("<!--CARDINAL_ZONE-->",zone_panel(session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_ZONE_POLICY-->" in data:
            data=data.replace("<!--CARDINAL_ZONE_POLICY-->",zone_panel(session[1],True),1)
        if profile=="bastion-f200" and "<!--CARDINAL_FIREWALL-->" in data:
            data=data.replace("<!--CARDINAL_FIREWALL-->",firewall_panel(session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_WAN_SUMMARY-->" in data:
            data=data.replace("<!--CARDINAL_WAN_SUMMARY-->",wan_summary(),1)
        if profile=="bastion-f200" and "<!--CARDINAL_ROUTING-->" in data:
            data=data.replace("<!--CARDINAL_ROUTING-->",routing_panel(session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_NETWORK-->" in data:
            data=data.replace("<!--CARDINAL_NETWORK-->",network_panel(session[1]),1)
        if profile=="bastion-f200" and "<!--CARDINAL_DRAFT-->" in data:
            # Resolve only known configuration routes; never trust a marker from input.
            s,g,p,t=_variant.route(self.path)
            data=data.replace("<!--CARDINAL_DRAFT-->",draft_panel(DRAFT_PAGES.get((g,p,t),()),session[1]),1)
        return self.respond(200,data)

    def do_POST(self):
        if not self.allowed(): return self.respond(403,"Forbidden")
        if self.path not in ("/login","/logout","/update/check","/update/install","/update/upload","/update/rollback","/config/upload","/config/select","/config/backup","/config/delete","/config/edit","/config/object-new","/config/object-add","/config/object-members","/config/object-remove","/network/apply","/network/commit","/network/rollback","/network/release","/network/vlan","/network/retry","/network/dhcp-save","/network/dhcp-remove","/network/dhcp-reserve","/network/dhcp-unreserve","/network/dhcp-retry","/network/route-add","/network/route-remove","/network/route-retry","/network/fw-add","/network/fw-edit","/network/fw-clone","/network/fw-rule-enable","/network/fw-rule-disable","/network/fw-remove","/network/fw-up","/network/fw-down","/network/fw-enable","/network/fw-disable","/network/fw-retry","/network/nat-add","/network/nat-remove","/network/dhcp-router","/network/wan-save","/network/wan-remove","/network/wan-retry","/network/wan-probe","/network/wan-discover","/network/dynamic-save","/network/dynamic-reconnect","/network/dynamic-remove","/network/uplink-enable","/network/uplink-disable","/network/uplink-retry","/network/dns-save","/network/dns-disable","/network/dns-probe","/network/zone-add","/network/zone-remove","/network/zone-assign","/network/zone-unassign","/network/zone-rule-add","/network/object-save","/network/object-remove","/network/object-rule-add"): return self.respond(405,"Not allowed")
        if self.headers.get("Origin")!=f"https://{self.server.server_address[0]}:{PORT}":
            return self.respond(403,"Invalid origin")
        if self.path.startswith("/update/"): return self.do_update()
        if self.path.startswith("/config/"): return self.do_config()
        if self.path.startswith("/network/"): return self.do_network()
        if self.headers.get_content_type()!="application/x-www-form-urlencoded" or self.headers.get("Transfer-Encoding"):
            return self.respond(400,"Invalid form")
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=8192: raise ValueError()
            values=parse_qs(self.rfile.read(size).decode("utf-8"),keep_blank_values=True,max_num_fields=4,strict_parsing=True)
            if any(len(v)!=1 for v in values.values()): raise ValueError()
        except (ValueError,UnicodeError,TimeoutError): return self.respond(400,"Invalid form")
        if self.path=="/logout":
            token,session=self.server.sessions.get(self.headers.get("Cookie"))
            if not session or not hmac.compare_digest(values.get("csrf",[""])[0].encode(),session[1].encode()):
                return self.respond(403,"Invalid session")
            self.server.sessions.revoke(token)
            return self.respond(303,cookie="cardinal_session=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0",location="/login")
        from http.cookies import SimpleCookie,CookieError
        try:
            cookies=SimpleCookie();cookies.load(self.headers.get("Cookie",""))
            challenge=cookies["cardinal_login"].value
            self.server.login_tokens.prune()
            valid=self.server.login_tokens.items.pop(challenge,None)
            if not valid or not hmac.compare_digest(challenge.encode(),values.get("csrf",[""])[0].encode()):
                return self.respond(403,"Invalid login request")
        except (KeyError,CookieError,ValueError):
            return self.respond(403,"Invalid login request")
        if not self.server.attempts.allow(): return self.login_page("Too many attempts. Try again in one minute.",429)
        password=values.get("password",[""])[0]
        verified=auth.verify(password,self.server.credentials)
        if values.get("username",[""])[0]!="admin" or not verified:
            return self.login_page("Invalid user name or password.",401)
        old,_=self.server.sessions.get(self.headers.get("Cookie"))
        self.server.sessions.revoke(old)
        token=self.server.sessions.create()
        return self.respond(303,cookie=f"cardinal_session={token}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=1800",location="/")

    def do_update(self):
        token,session=self.server.sessions.get(self.headers.get("Cookie"))
        if not session or profile_name()!="bastion-f200": return self.respond(403,"Forbidden")
        if self.headers.get("Transfer-Encoding"): return self.respond(400,"Invalid form")
        op=self.path.rsplit("/",1)[1]
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=(UPDATE_MAX+16384 if op=="upload" else 8192): raise ValueError()
            raw=self.rfile.read(size)
            if len(raw)!=size: raise ValueError()
            payload=b""
            if op=="upload":
                if self.headers.get_content_type()!="multipart/form-data": raise ValueError()
                ct=self.headers["Content-Type"]
                if "\r" in ct or "\n" in ct: raise ValueError()
                msg=BytesParser(policy=policy.default).parsebytes(b"Content-Type: "+ct.encode("ascii")+b"\r\nMIME-Version: 1.0\r\n\r\n"+raw)
                if not msg.is_multipart() or msg.defects: raise ValueError()
                fields={}
                for part in msg.iter_parts():
                    name=part.get_param("name",header="content-disposition")
                    if name not in ("csrf","package") or name in fields or part.is_multipart(): raise ValueError()
                    fields[name]=part.get_payload(decode=True)
                if set(fields)!={"csrf","package"}: raise ValueError()
                csrf=fields["csrf"];payload=fields["package"]
                if not payload or len(payload)>UPDATE_MAX: raise ValueError()
            else:
                if self.headers.get_content_type()!="application/x-www-form-urlencoded": raise ValueError()
                vals=parse_qs(raw.decode(),strict_parsing=True,max_num_fields=1)
                if set(vals)!={"csrf"} or len(vals["csrf"])!=1: raise ValueError()
                csrf=vals["csrf"][0].encode()
            if not hmac.compare_digest(csrf,session[1].encode()): return self.respond(403,"Invalid session")
            update_request({"check":b"C","install":b"I","upload":b"U","rollback":b"R"}[op],payload)
        except (ValueError,UnicodeError,TypeError,KeyError): return self.respond(400,"Invalid update request")
        except OSError: return self.respond(503,"Update worker busy or unavailable")
        return self.respond(303,location=UPDATE_PAGE)

    def do_config(self):
        _,session=self.server.sessions.get(self.headers.get("Cookie"))
        if not session or profile_name()!="bastion-f200": return self.respond(403,"Forbidden")
        if self.headers.get("Transfer-Encoding"): return self.respond(400,"Invalid form")
        op=self.path.rsplit("/",1)[1]
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=(CONFIG_MAX+16384 if op=="upload" else 8192): raise ValueError()
            raw=self.rfile.read(size)
            if len(raw)!=size: raise ValueError()
            payload=b""
            if op=="upload":
                if self.headers.get_content_type()!="multipart/form-data": raise ValueError()
                ct=self.headers["Content-Type"]
                if "\r" in ct or "\n" in ct: raise ValueError()
                msg=BytesParser(policy=policy.default).parsebytes(b"Content-Type: "+ct.encode("ascii")+b"\r\nMIME-Version: 1.0\r\n\r\n"+raw)
                if not msg.is_multipart() or msg.defects: raise ValueError()
                parts={}
                for part in msg.iter_parts():
                    name=part.get_param("name",header="content-disposition")
                    if name not in ("csrf","package") or name in parts or part.is_multipart(): raise ValueError()
                    parts[name]=part
                if set(parts)!={"csrf","package"}: raise ValueError()
                csrf=parts["csrf"].get_payload(decode=True)
                payload=parts["package"].get_payload(decode=True)
                fields={"name":parts["package"].get_filename() or ""}
            elif op.startswith("object-"):
                if self.headers.get_content_type()!="application/x-www-form-urlencoded": raise ValueError()
                vals=parse_qs(raw.decode(),strict_parsing=True,keep_blank_values=True,max_num_fields=5)
                action=op.removeprefix("object-")
                expected={"csrf","id"} if action=="new" else {"csrf","id","kind","name"}|({"value"} if action in ("add","members") else set())
                if set(vals)!=expected or any(len(v)!=1 for v in vals.values()): raise ValueError()
                f={k:v[0] for k,v in vals.items()}
                if not hmac.compare_digest(f["csrf"].encode(),session[1].encode()): return self.respond(403,"Invalid session")
                if action=="new":
                    if f["id"]: raise ValueError("Invalid draft")
                    object_new_draft(config_store())
                else:
                    object_change(config_store(),f["id"],action,f["kind"],f["name"],f.get("value",""))
                return self.respond(303,location=CONFIG_PAGE)
            elif op=="edit":
                if self.headers.get_content_type()!="application/x-www-form-urlencoded": raise ValueError()
                vals=parse_qs(raw.decode(),strict_parsing=True,max_num_fields=4)
                if set(vals)!={"csrf","id","line","value"} or any(len(v)!=1 for v in vals.values()): raise ValueError()
                if not hmac.compare_digest(vals["csrf"][0].encode(),session[1].encode()): return self.respond(403,"Invalid session")
                if not re.fullmatch(r"[0-9]{1,7}",vals["line"][0]): raise ValueError()
                draft_edit(config_store(),vals["id"][0],int(vals["line"][0]),vals["value"][0])
                return self.respond(303,location=CONFIG_PAGE)
            else:
                if self.headers.get_content_type()!="application/x-www-form-urlencoded": raise ValueError()
                vals=parse_qs(raw.decode(),strict_parsing=True,max_num_fields=2)
                if set(vals)!={"csrf","id"} or any(len(v)!=1 for v in vals.values()): raise ValueError()
                csrf=vals["csrf"][0].encode();fields={"id":vals["id"][0]}
            if not hmac.compare_digest(csrf,session[1].encode()): return self.respond(403,"Invalid session")
            config_action(config_store(),op,fields,payload)
        except (ValueError,UnicodeError,TypeError,KeyError): return self.respond(400,"Invalid configuration or request")
        except OSError: return self.respond(503,"Configuration storage unavailable")
        return self.respond(303,location=CONFIG_PAGE)

    def do_network(self):
        _,session=self.server.sessions.get(self.headers.get("Cookie"))
        if not session or profile_name()!="bastion-f200": return self.respond(403,"Forbidden")
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/x-www-form-urlencoded":
            return self.respond(400,"Invalid form")
        op=self.path.rsplit("/",1)[1]
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=4096:raise ValueError("Invalid request size")
            raw=self.rfile.read(size)
            if len(raw)!=size:raise ValueError("Incomplete request")
            vals=parse_qs(raw.decode(),strict_parsing=True,keep_blank_values=True,max_num_fields=10 if op=="fw-edit" else 9)
            expected={"csrf"}|({"nic","role","address","mtu"} if op=="apply" else {"nic","role","address","mtu","vid"} if op=="vlan" else {"name"} if op in ("release","dhcp-remove") else {"name","start","end","lease","dns"} if op=="dhcp-save" else {"name","mac","address"} if op=="dhcp-reserve" else {"name","mac"} if op=="dhcp-unreserve" else {"name","enabled"} if op=="dhcp-router" else {"lan","wan","gateway"} if op=="wan-save" else {"nic"} if op=="dynamic-save" else {"lan"} if op=="uplink-enable" else {"mode","servers"} if op=="dns-save" else {"name","destination","gateway","metric"} if op=="route-add" else {"destination"} if op=="route-remove" else {"name","kind","value"} if op=="object-save" else {"name"} if op=="object-remove" else {"source","destination","src","dst","service","verdict","log"} if op=="object-rule-add" else {"zone"} if op in ("zone-add","zone-remove") else {"zone","name"} if op in ("zone-assign","zone-unassign") else {"source","destination","src","dst","protocol","port","verdict","log"} if op in ("fw-add","zone-rule-add") else {"id","source","destination","src","dst","protocol","port","verdict","log"} if op=="fw-edit" else {"id"} if op in ("fw-remove","fw-up","fw-down","fw-clone","fw-rule-enable","fw-rule-disable","nat-remove") else {"mode","lan","wan","network"}|({"protocol","external","target","internal"} if vals.get("mode")==["dnat"] else set()) if op=="nat-add" else set())
            if set(vals)!=expected or any(len(v)!=1 for v in vals.values()):raise ValueError("Invalid request fields")
            f={k:v[0] for k,v in vals.items()}
            if not hmac.compare_digest(f["csrf"].encode(),session[1].encode()):return self.respond(403,"Invalid session")
            req={"action":op}
            if op in ("apply","vlan"):
                n,m=f["nic"].split("|")
                req.update(name=n,mac=m,role=f["role"],address=f["address"],mtu=int(f["mtu"]))
                if op=="vlan":
                    vid=int(f["vid"]);req.update(parent=n,name=f"cvlan{vid}",vlan_id=vid)
            elif op in ("release","dhcp-remove"):req["name"]=f["name"]
            elif op=="dhcp-save":req.update(name=f["name"],start=f["start"],end=f["end"],lease=int(f["lease"]),dns=[x.strip() for x in f["dns"].split(",") if x.strip()])
            elif op in ("dhcp-reserve","dhcp-unreserve"):
                req.update(name=f["name"],mac=f["mac"].lower())
                if op=="dhcp-reserve":req["address"]=f["address"]
            elif op=="dhcp-router":
                if f["enabled"] not in ("yes","no"):raise ValueError("Invalid router option")
                req.update(name=f["name"],enabled=f["enabled"]=="yes")
            elif op=="dns-save":req.update(mode=f["mode"],servers=[x.strip() for x in f["servers"].split(",") if x.strip()])
            elif op=="uplink-enable":req["lan"]=f["lan"]
            elif op=="dynamic-save":
                name,mac=f["nic"].split("|");req.update(name=name,mac=mac)
            elif op=="wan-save":req.update({k:f[k] for k in ("lan","wan","gateway")})
            elif op=="route-add":req.update(name=f["name"],destination=f["destination"],gateway=f["gateway"],metric=int(f["metric"]))
            elif op=="route-remove":req["destination"]=f["destination"]
            elif op in ("object-save","object-remove"):
                req.update({k:v for k,v in f.items() if k!="csrf"})
            elif op=="object-rule-add":
                if f["log"] not in ("yes","no"):raise ValueError("Invalid logging option")
                req.update({k:f[k] for k in ("source","destination","src","dst","service","verdict")},log=f["log"]=="yes")
            elif op in ("zone-add","zone-remove","zone-assign","zone-unassign"):
                req.update(zone=f["zone"])
                if "name" in f:req["name"]=f["name"]
            elif op in ("fw-add","fw-edit","zone-rule-add"):
                if f["log"] not in ("yes","no"):raise ValueError("Invalid logging option")
                req.update({k:f[k] for k in ("source","destination","src","dst","protocol","port","verdict")},log=f["log"]=="yes")
                if op=="fw-edit":req["id"]=f["id"]
            elif op in ("fw-remove","fw-up","fw-down","fw-clone","fw-rule-enable","fw-rule-disable","nat-remove"):req["id"]=f["id"]
            elif op=="nat-add":
                req.update({k:f[k] for k in ("mode","lan","wan","network")})
                if f["mode"]=="dnat":req.update(protocol=f["protocol"],external=int(f["external"]),target=f["target"],internal=int(f["internal"]))
            network_request(req)
        except (ValueError,TypeError,KeyError,UnicodeError) as exc:
            return self.respond(400,'<p>'+html.escape(str(exc))+'</p><a href="'+html.escape(NETWORK_PAGE,quote=True)+'">Return to Ethernet</a>')
        except OSError:return self.respond(503,"Network worker unavailable")
        return self.respond(303,location=NAT_PAGE if op.startswith("nat-") else FIREWALL_PAGE if op.startswith("fw-") or op in ("zone-rule-add","object-rule-add") else OBJECT_PAGE if op.startswith("object-") else ZONE_PAGE if op.startswith("zone-") else ROUTING_PAGE if op.startswith(("route-","wan-","dynamic-","uplink-","dns-")) else NETWORK_PAGE)

    def log_message(self,fmt,*args): pass

class BoundServer(HTTPServer):
    allow_reuse_address = True
    def __init__(self, iface, addr):
        self.interface = iface
        self.network = addr.network
        super().__init__((str(addr.ip),PORT), Handler, bind_and_activate=False)
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, iface.encode()+b"\0")
            self.credentials=json.loads((auth.ROOT/'credentials.json').read_text())
            if not isinstance(self.credentials,dict) or set(self.credentials)!={"salt","hash"}:
                raise ValueError("Invalid credential record")
            self.tls=auth.context()
            self.sessions=auth.Sessions()
            self.login_tokens=auth.Sessions()
            self.attempts=auth.Attempts()
            self.server_bind()
            self.server_activate()
            self.timeout = 1
        except Exception:
            self.server_close()
            raise
    def get_request(self):
        conn,addr = super().get_request()
        conn.settimeout(3)
        try: return self.tls.wrap_socket(conn,server_side=True),addr
        except (OSError,ssl.SSLError):
            conn.close()
            raise

def publish(iface=None, addr=None, reason="disabled"):
    state = {"interface":iface,"ip":str(addr.ip) if addr else None,"port":PORT,
             "reason":reason,"updated":time.time()}
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state),encoding="ascii")
    os.chmod(tmp,0o644)
    tmp.replace(STATE)

def serve():
    server = None
    current = None
    while True:
        iface, addr = None, None
        reason = "select-management-interface"
        try:
            iface = selected_interface()
            if iface:
                candidates = addresses(iface)
                addr = candidates[0] if candidates else None
                reason = "no-ipv4" if not addr else "listening"
        except (ValueError,OSError,subprocess.SubprocessError):
            reason = "interface-unavailable"
        target = (iface,addr) if addr else None
        if target != current:
            if server:
                server.server_close()
            server, current = None, None
            if target:
                try:
                    server = BoundServer(iface,addr)
                    current = target
                except FileNotFoundError:
                    reason = "auth-required"
                except (OSError,ValueError):
                    reason = "bind-failed"
        if server is None:
            publish(iface,reason=reason)
            time.sleep(2)
        else:
            publish(iface,addr,"listening")
            server.handle_request()

def initialize_auth(password=None):
    import grp
    if password is None and not sys.stdin.isatty():
        raise ValueError("Local interactive terminal required")
    root=auth.ROOT
    group=grp.getgrnam("cardinal-web").gr_gid
    print("Web administrator: admin; SSH and local Linux administrator: root (same password)")
    if password is None:
        if (root/"credentials.json").exists() and input("Reset web and root password and sessions? [y/N]: ").lower()!="y":
            return False
        password=getpass.getpass("New administrator password (at least 12 characters): ")
        if password!=getpass.getpass("Repeat password: "):
            raise ValueError("Passwords do not match")
    if any(c in password for c in ("\n","\r","\0",":")):
        raise ValueError("Password must not contain line breaks, NUL or colon")
    entry=auth.record(password)
    root.mkdir(mode=0o750,parents=True,exist_ok=True)
    os.chown(root,0,group);root.chmod(0o750)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        tmp=Path(tmp)
        if not (root/"server.key").exists() or not (root/"server.crt").exists():
            try:
                iface=selected_interface()
                ips=addresses(iface) if iface else []
            except (OSError,ValueError,subprocess.SubprocessError):
                ips=[]
            san="DNS:cardinal"
            for addr in ips: san+=",IP:"+str(addr.ip)
            subprocess.run(["openssl","req","-x509","-newkey","rsa:3072","-sha256","-nodes","-days","365","-subj","/CN=CARDINAL","-addext","subjectAltName="+san,"-keyout",str(tmp/"server.key"),"-out",str(tmp/"server.crt")],check=True,timeout=60,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            for name in ("server.key","server.crt"):
                f=tmp/name;os.chown(f,0,group);f.chmod(0o640);f.replace(root/name)
        # Do not keep SSH enabled across a failed password reconfiguration.
        (root/"ssh-enabled").unlink(missing_ok=True)
        # chpasswd reads only from stdin; no secret in command arguments or logs.
        subprocess.run(["chpasswd"],input="root:"+password+"\n",text=True,check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        f=tmp/"credentials.json"
        f.write_text(json.dumps(entry),encoding="ascii")
        os.chown(f,0,group);f.chmod(0o640);f.replace(root/f.name)
        marker=tmp/"ssh-enabled"
        marker.touch();marker.chmod(0o600);marker.replace(root/marker.name)
    print("Verify the self-signed certificate fingerprint on this local console:")
    subprocess.run(["openssl","x509","-in",str(root/"server.crt"),"-noout","-fingerprint","-sha256"],check=True)
    return True

def main():
    if sys.argv[1:]==['config-storage-setup']:
        configure_storage()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["serve","setup","select","disable","interfaces","auth-setup","auth-install"])
    parser.add_argument("interface",nargs="?")
    args = parser.parse_args()
    if args.command == "serve":
        serve()
    elif args.command == "interfaces":
        subprocess.run(["ip","-br","-4","address"],check=True)
    else:
        if os.geteuid() != 0:
            parser.error("Run as root or with sudo")
        sys.path.insert(0,"/usr/local/lib/cardinal")
        import cardinal_provision as provision
        try:
            if args.command == "auth-install":
                if sys.stdin.isatty():
                    parser.error("Installer input required")
                password=sys.stdin.read(1024)
                if not password.endswith("\n"):
                    raise ValueError("Incomplete installer password")
                initialize_auth(password[:-1])
                return
            elif args.command == "auth-setup":
                if not initialize_auth(): return
            elif args.command == "setup":
                if not provision.setup():
                    return
            elif args.command == "select":
                name=args.interface or ""
                links={n:m for _,n,m in provision.inventory()}
                if name not in links:
                    parser.error("Select an existing Ethernet interface")
                print("Use only a trusted isolated management LAN, not WAN.")
                if input("Enable read-only HTTPS management? [y/N]: ").strip().lower()!="y":
                    return
                provision.provision(name,links[name],"dhcp")
            else:
                # Disable both listeners without deleting the user's IP setup.
                CONFIG.unlink(missing_ok=True)
            if args.command in ("setup","select"):
                subprocess.run(["systemctl","restart","cardinal-network-bootstrap.service"],check=False)
        except (ValueError,OSError,EOFError,subprocess.SubprocessError) as exc:
            parser.exit(2,f"Management setup failed: {exc}\n")
        subprocess.run(["systemctl","restart","cardinal-web.service"],check=True)
        subprocess.run(["systemctl","restart","cardinal-ssh.service"],check=True)
        subprocess.run(["systemctl","start","cardinal-banner.service"],check=False)
        print("Management selection updated; check console for current listener.")

if __name__ == "__main__":
    main()
