#!/usr/bin/env python3
"""BASTION F 200 read-only web workspace. No configuration mutations."""
import html
import json
from pathlib import Path
import platform
import shutil
import subprocess
import time
from urllib.parse import urlencode, urlsplit, parse_qs

ROOT = Path(__file__).resolve().parent
NAV = json.loads((ROOT / "navigation.json").read_text(encoding="utf-8"))
CSS = (ROOT / "style.css").read_text(encoding="utf-8")
def esc(v): return html.escape(str(v), quote=True)

def route(path):
    u=urlsplit(path)
    if u.path not in ("/","/ui") or u.fragment:
        raise ValueError("Unknown page")
    q=parse_qs(u.query,keep_blank_values=True,max_num_fields=4)
    if set(q)-{"section","group","page","tab"} or any(len(v)!=1 for v in q.values()):
        raise ValueError("Invalid page")
    s=q.get("section",["Dashboard"])[0]
    groups=NAV.get(s)
    if groups is None: raise ValueError("Unknown section")
    g=q.get("group",[next(iter(groups))])[0]
    pages=groups.get(g)
    if pages is None: raise ValueError("Unknown group")
    p=q.get("page",[next(iter(pages))])[0]
    tabs=pages.get(p)
    if tabs is None: raise ValueError("Unknown page")
    t=q.get("tab",[tabs[0]])[0]
    if t not in tabs: raise ValueError("Unknown tab")
    return s,g,p,t

def href(s,g=None,p=None,t=None):
    return esc("/ui?"+urlencode({k:v for k,v in zip(("section","group","page","tab"),(s,g,p,t)) if v is not None}))

def read(path):
    try: return Path(path).read_text().strip()
    except OSError: return ""

def collect():
    data={"interfaces":None,"routes":None,"memory":None,"disk":None,"cpu":None}
    for key,cmd in (("interfaces",["ip","-j","address","show"]),("routes",["ip","-j","-4","route","show"])):
        try: data[key]=json.loads(subprocess.check_output(cmd,text=True,timeout=2,stderr=subprocess.DEVNULL))
        except (OSError,ValueError,subprocess.SubprocessError): pass
    try:
        m={k:int(v.split()[0]) for k,v in (line.split(":",1) for line in read("/proc/meminfo").splitlines())}
        data["memory"]=round(100*(m["MemTotal"]-m["MemAvailable"])/m["MemTotal"],1)
    except (ValueError,KeyError,IndexError,ZeroDivisionError): pass
    try:
        d=shutil.disk_usage("/")
        data["disk"]=round(100*d.used/d.total,1)
    except (OSError,ZeroDivisionError): pass
    # CPU usage measured between two real samples, not load average or invented values.
    try:
        def cpu():
            vals=list(map(int,read("/proc/stat").splitlines()[0].split()[1:9]))
            return sum(vals),vals[3]+vals[4]
        a,b=cpu();time.sleep(.12);c,d=cpu()
        if c>a: data["cpu"]=round(100*(1-(d-b)/(c-a)),1)
    except (ValueError,IndexError): pass
    for link in data["interfaces"] or []:
        name=link.get("ifname","")
        if "/" in name or name in (".",".."): continue
        base=Path("/sys/class/net")/name/"statistics"
        for k in ("rx_bytes","tx_bytes"):
            try: link[k]=int(read(base/k))
            except ValueError: link[k]=None
    return data

def panel(title,content):
    return f'<section class="panel"><h2>{esc(title)}</h2>{content}</section>'

def table(headers,rows,empty="No entries"):
    th="".join(f"<th scope='col'>{esc(x)}</th>" for x in headers)
    tr="".join("<tr>"+"".join(f"<td>{esc(x)}</td>" for x in row)+"</tr>" for row in rows)
    if not tr: tr=f'<tr><td colspan="{len(headers)}" class="muted">{esc(empty)}</td></tr>'
    return f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'

def interfaces(data):
    return [x for x in data.get("interfaces") or [] if x.get("ifname")!="lo"]

def address(link):
    return ", ".join(f"{a['local']}/{a['prefixlen']}" for a in link.get("addr_info",[]) if a.get("family")=="inet") or "—"

def port_table(data,iface,traffic=False):
    rows=[]
    for link in interfaces(data):
        name=link.get("ifname","")
        state="Link up" if "LOWER_UP" in link.get("flags",[]) else "No carrier"
        if traffic:
            rows.append((name,state,link.get("tx_bytes") if link.get("tx_bytes") is not None else "Unavailable",link.get("rx_bytes") if link.get("rx_bytes") is not None else "Unavailable"))
        else: rows.append((name,state,address(link),"Management" if name==iface else "Unassigned"))
    return table(("Interface","Link","Tx bytes","Rx bytes") if traffic else ("Interface","Link","IPv4 address","Role"),rows,"Interface data unavailable" if data.get("interfaces") is None else "No interfaces detected")

def meter(title,value):
    if value is None: return panel(title,'<p class="muted">Unavailable</p>')
    v=max(0,min(100,float(value)))
    return panel(title,f'<div class="meter"><div style="width:{v}%"></div></div><div class="value">{v:.1f}%</div>')

def appliance(data,iface):
    links=interfaces(data)
    # Diagram is an original illustration of actual attached NICs, not an invented mapping.
    ports=[]
    for link in links:
        name=link.get("ifname","")
        active="LOWER_UP" in link.get("flags",[])
        ports.append(f'<div class="port"><div class="port-label">{esc(name)}</div><div class="jack {"up" if active else ""}"><i></i><i></i><span>▥</span></div><small>{esc("MGMT" if name==iface else "NIC")}</small></div>')
    return '<div class="device"><div class="device-brand"><b>BASTION</b><span>F 200</span><small>CARDINAL OS</small></div><div class="ports">'+("".join(ports) or "<p>No detected interfaces</p>")+'</div></div><p class="muted">Virtual device · detected interfaces only; physical port mapping not configured.</p>'

def dashboard(version,host,ip,iface,uptime,data):
    metrics="".join(meter(n,data.get(k)) for n,k in (("CPU Usage","cpu"),("Memory Usage","memory"),("Flash / Root FS Usage","disk")))
    metrics+=panel("Active Sessions",'<p><a href="'+href("Monitor","Traffic Statistics","Session Monitor")+'">Open Session Monitor</a></p>')
    metrics+="".join(panel(n,'<p class="muted">Not implemented</p>') for n in ("USB Storage Usage","DHCP Table","Number of Login Users","Current Login User","VPN Status","SSL VPN Status"))
    info=table(("Property","Value"),[("System Name",host),("Model","BASTION F 200"),("Firmware Version","v"+version),("Kernel",platform.release())])
    state=table(("Property","Value"),[("Web service","Online"),("System Uptime",uptime),("Current Date/Time",time.strftime("%Y-%m-%d %H:%M:%S %Z")),("Management",f"{ip}:8443 ({iface})")])
    body=panel("Virtual Device",appliance(data,iface))+'<div class="split">'+panel("Device Information",info)+panel("System Status",state)+'</div>'
    body+="<!--CARDINAL_WAN_SUMMARY-->"
    body+=panel("Tx/Rx Statistics",port_table(data,iface,True)+'<p class="muted">Cumulative counters since interface start. Rate history not yet implemented.</p>')
    body+=panel("The Latest Logs",'<p class="muted">Log integration not implemented.</p>')
    return '<div class="dashboard"><aside class="metrics">'+metrics+'</aside><div class="widgets">'+body+'</div></div>'

def content(s,g,p,t,version,host,ip,iface,uptime,data):
    if s=="Maintenance" and t=="Configuration File": return "<!--CARDINAL_CONFIG-->"
    if s=="Maintenance" and t=="Firmware Management": return "<!--CARDINAL_FIRMWARE-->"
    if s=="Dashboard" and t=="General": return dashboard(version,host,ip,iface,uptime,data)
    if s=="Monitor" and p=="DHCP Table":return "<!--CARDINAL_DHCP_MONITOR-->"
    if s=="Monitor" and p=="Session Monitor":return "<!--CARDINAL_SESSION_MONITOR-->"
    if s=="Monitor" and p in ("Port Statistics","Interface Status","Traffic Statistics"):
        return panel(p,port_table(data,iface,p!="Interface Status"))
    if s=="Configuration" and p=="NAT" and t=="NAT": return "<!--CARDINAL_NAT--><!--CARDINAL_DRAFT-->"
    if s=="Configuration" and g=="Object" and t in ("Address","Address Group","Service","Service Group"): return "<!--CARDINAL_OBJECT_"+t.upper().replace(" ","_")+"--><!--CARDINAL_DRAFT-->"
    if s=="Configuration" and p=="Zone" and t=="Zone": return "<!--CARDINAL_ZONE--><!--CARDINAL_DRAFT-->"
    if s=="Configuration" and p=="Policy Control" and t=="Policy": return "<!--CARDINAL_FIREWALL--><!--CARDINAL_ZONE_POLICY--><!--CARDINAL_OBJECT_POLICY--><!--CARDINAL_DRAFT-->"
    if s=="Configuration" and p=="Interface" and t=="VLAN": return "<!--CARDINAL_NETWORK--><!--CARDINAL_DHCP--><!--CARDINAL_DRAFT-->"
    if s=="Configuration" and ((p=="Interface" and t in ("PPP","Trunk")) or (p=="Routing" and t=="Policy Route") or (p=="NAT" and t=="NAT") or (g=="Object" and t in ("Address","Address Group","Service","Service Group","Zone")) or (p=="Policy Control" and t=="Policy")):
        return "<!--CARDINAL_DRAFT-->"
    if s=="Configuration" and p=="Interface" and t in ("Ethernet","Port"):
        return panel("Configuration",'<div class="toolbar"><button disabled>Add</button><button disabled>Edit</button><button disabled>Remove</button><button disabled>Activate</button><button disabled>Inactivate</button></div>'+port_table(data,iface)+'<p class="muted">Read-only inventory; no port or zone configuration applied.</p>')+'<!--CARDINAL_NETWORK--><!--CARDINAL_DHCP--><!--CARDINAL_DRAFT-->'
    if s=="Configuration" and p=="Routing" and t=="Static Route":
        rows=[(r.get("dst","default"),r.get("gateway","—"),r.get("dev","—"),r.get("metric","—")) for r in data.get("routes") or []]
        return panel("Observed IPv4 routing table",table(("Destination","Next Hop","Interface","Metric"),rows,"Routing data unavailable" if data.get("routes") is None else "No routes")+'<p class="muted">Observed kernel routes, not saved static-route configuration.</p>')+'<!--CARDINAL_ROUTING--><!--CARDINAL_DRAFT-->'
    if s=="Configuration" and p=="Host Name": return panel(p,table(("Property","Value"),[("System Name",host)])+'<button disabled>Apply</button>')+'<!--CARDINAL_DRAFT-->'
    if s=="Quick Setup": return panel("Quick Setup",'<p>Management setup is currently performed in the local installer or console.</p><code>sudo cardinal-management setup</code><p>Browser setup and configuration are planned.</p>')
    return panel(t,'<div class="pending"><strong>Not implemented in this release</strong><p>This navigation entry is available for orientation. No configuration, simulated results or active service is provided.</p></div>')

def render(path,version,host,ip,iface,uptime,data=None):
    s,g,p,t=route(path)
    data=collect() if data is None else data
    sections=[]
    symbols=["◫","✧","▥","⚙","⚒"]
    for i,name in enumerate(NAV):
        sections.append(f'<a class="rail-link {"active" if name==s else ""}" href="{href(name)}" title="{esc(name)}" aria-label="{esc(name)}"><span>{symbols[i]}</span><small>{esc(name)}</small></a>')
    groups=[]
    for group,pages in NAV[s].items():
        if len(pages)==1 and next(iter(pages))==group:
            groups.append(f'<a class="nav-group {"chosen" if g==group else ""}" href="{href(s,group)}">{esc(group)}</a>')
        else:
            children="".join(f'<a class="nav-leaf {"chosen" if (g,p)==(group,page) else ""}" href="{href(s,group,page)}">{esc(page)}</a>' for page in pages)
            groups.append(f'<details {"open" if g==group else ""}><summary>{esc(group)}</summary>{children}</details>')
    tabs="".join(f'<a class="tab {"selected" if x==t else ""}" href="{href(s,g,p,x)}">{esc(x)}</a>' for x in NAV[s][g][p])
    side="" if s=="Dashboard" else '<nav class="tree" aria-label="Section navigation"><h3>'+esc(s.upper())+'</h3>'+"".join(groups)+'</nav>'
    logo='<svg viewBox="0 0 80 80" aria-hidden="true"><path d="M40 3 72 21 72 59 40 77 8 59 8 21Z M40 11 65 26 65 54 40 69 15 54 15 26Z" fill="none" stroke="#dcaf64" stroke-width="2"/><path d="M53 28 40 20 24 30 24 50 40 60 53 52" fill="none" stroke="#f5d99a" stroke-width="5"/></svg>'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>BASTION F 200 | {esc(t)}</title><style>{CSS}</style></head><body><header>{logo}<div class="brand"><b>CARDINAL OS</b><small>BASTION F 200</small></div><span class="version">v{esc(version)}</span><div class="header-right"><span class="lab">LAB · DRAFT ONLY</span><a href="{href(s,g,p,t)}" aria-label="Refresh current page">↻ Refresh</a></div></header><div class="layout"><nav class="rail" aria-label="Main navigation">{"".join(sections)}</nav>{side}<main><nav class="tabs" aria-label="Page tabs">{tabs}</nav><div class="workspace"><div class="crumb">{esc(s)} / {esc(g)} / {esc(t)}</div>{content(s,g,p,t,version,host,ip,iface,uptime,data)}</div></main></div><footer>Control. Protect. Maintain. · Authenticated HTTPS preview · isolated trusted LAN only</footer></body></html>'''
