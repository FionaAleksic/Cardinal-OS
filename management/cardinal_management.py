#!/usr/bin/env python3
"""Read-only management preview. Never bind an unspecified interface."""
import argparse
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
PORT = 8080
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
<article><h3>HOSTNAME</h3><strong>{h}</strong></article><article><h3>MANAGEMENT</h3><strong>{a}</strong><p class="muted">{n}</p></article><article><h3>UPTIME</h3><strong>{u}</strong></article><article><h3>WEB SERVICE</h3><strong>Online</strong><p class="muted">HTTP / 8080</p></article></div>
<article><h3>NETWORK SERVICES</h3><p>Configuration, routing, DHCP and firewall controls are not available in this preview.</p></article>
<p class="note">Isolated lab only. No authentication or HTTPS in this version. Do not expose this service to the Internet or untrusted networks.</p><p><a href="/">Refresh dashboard</a></p></main><footer>Control. Protect. Maintain.</footer></html>"""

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

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if ipaddress.IPv4Address(self.client_address[0]) not in self.server.network:
            self.send_error(403)
            return
        uptime = int(float(Path("/proc/uptime").read_text().split()[0]))
        version=Path("/etc/cardinal/version").read_text().strip()
        args=(version,platform.node(),self.server.server_address[0],self.server.interface,f"{uptime//3600}h {(uptime%3600)//60}m")
        try:
            profile=Path("/etc/cardinal/profile").read_text().strip()
        except FileNotFoundError:
            profile="foundation"
        if profile=="bastion-f200":
            try:
                data=variant_page(self.path,*args).encode()
            except ValueError:
                self.send_error(404)
                return
            except (OSError,ImportError):
                self.send_error(503)
                return
        elif profile=="foundation" and self.path=="/":
            data=page(*args).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        for k,v in {"Content-Type":"text/html; charset=utf-8","Content-Length":str(len(data)),
                    "Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                    "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
                    "Referrer-Policy":"no-referrer"}.items():
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, fmt, *args):
        pass

class BoundServer(HTTPServer):
    allow_reuse_address = True
    def __init__(self, iface, addr):
        self.interface = iface
        self.network = addr.network
        super().__init__((str(addr.ip),PORT), Handler, bind_and_activate=False)
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, iface.encode()+b"\0")
            self.server_bind()
            self.server_activate()
            self.timeout = 1
        except Exception:
            self.server_close()
            raise
    def get_request(self):
        conn,addr = super().get_request()
        conn.settimeout(2)
        return conn,addr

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
                except OSError:
                    reason = "bind-failed"
        if server is None:
            publish(iface,reason=reason)
            time.sleep(2)
        else:
            publish(iface,addr,"listening")
            server.handle_request()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["serve","setup","select","disable","interfaces"])
    parser.add_argument("interface",nargs="?")
    args = parser.parse_args()
    if args.command == "serve":
        serve()
    elif args.command == "interfaces":
        subprocess.run(["ip","-br","-4","address"],check=True)
    else:
        if os.geteuid() != 0:
            parser.error("Run as root or with sudo")
        import sys
        sys.path.insert(0,"/usr/local/lib/cardinal")
        import cardinal_provision as provision
        try:
            if args.command == "setup":
                if not provision.setup():
                    return
            elif args.command == "select":
                name=args.interface or ""
                links={n:m for _,n,m in provision.inventory()}
                if name not in links:
                    parser.error("Select an existing Ethernet interface")
                print("Use only a trusted isolated management LAN, not WAN.")
                if input("Enable read-only HTTP management? [y/N]: ").strip().lower()!="y":
                    return
                provision.provision(name,links[name],"dhcp")
            else:
                # Disable the web listener without deleting the user's IP setup.
                CONFIG.unlink(missing_ok=True)
            if args.command != "disable":
                subprocess.run(["systemctl","restart","cardinal-network-bootstrap.service"],check=False)
        except (ValueError,OSError,EOFError,subprocess.SubprocessError) as exc:
            parser.exit(2,f"Management setup failed: {exc}\n")
        subprocess.run(["systemctl","restart","cardinal-web.service"],check=True)
        subprocess.run(["systemctl","start","cardinal-banner.service"],check=False)
        print("Management selection updated; check console for current listener.")

if __name__ == "__main__":
    main()
