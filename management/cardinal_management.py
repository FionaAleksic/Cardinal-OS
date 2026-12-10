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
from urllib.parse import parse_qs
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
    info=" · ".join(e(state[k]) for k in ("state","target","message") if k in state)
    return (f'<section class="panel"><h2>Firmware Status</h2><p>Application version: v{e(version)}</p>'
        f'<p>Status: {info}</p><p><a href="{e(UPDATE_PAGE)}">Refresh status</a></p>'
        '<p>Signed application updates only. Boot partitions, kernel and system packages are not replaced. Live changes are temporary.</p></section>'
        '<section class="panel"><h2>Online Firmware Upgrade</h2><p>Development channel · BASTION F 200 · GitHub Releases</p>'
        +form("check","Check for Updates")
        +(form("install","Install Verified Update") if state.get("state")=="available" else "")
        +'</section><section class="panel"><h2>Local Firmware Upgrade</h2>'
        f'<form method="post" action="/update/upload" enctype="multipart/form-data">{token}'
        '<input type="file" name="package" accept=".cup" required><button type="submit">Upload and Install</button></form></section>'
        '<section class="panel"><h2>Previous Application Version</h2><p>Restore last backed-up application files; settings are retained.</p>'
        +form("rollback","Rollback")+'</section>')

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
        return self.respond(200,data)

    def do_POST(self):
        if not self.allowed(): return self.respond(403,"Forbidden")
        if self.path not in ("/login","/logout","/update/check","/update/install","/update/upload","/update/rollback"): return self.respond(405,"Not allowed")
        if self.headers.get("Origin")!=f"https://{self.server.server_address[0]}:{PORT}":
            return self.respond(403,"Invalid origin")
        if self.path.startswith("/update/"): return self.do_update()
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
