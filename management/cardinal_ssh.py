#!/usr/bin/env python3
"""Management-only SSH listener; OpenSSH handles each accepted connection."""
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
if __package__:
    from . import cardinal_management as web
else:
    sys.path.insert(0,"/usr/local/lib/cardinal")
    import cardinal_management as web
CONF="/etc/cardinal/sshd_config"
MAX_CONNECTIONS=16
STATE=Path('/run/cardinal-ssh/status.json')

def listen(iface,addr):
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,iface.encode()+b"\0")
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind((str(addr.ip),22))
        sock.listen(16)
        sock.settimeout(1)
        return sock
    except Exception:
        sock.close()
        raise

def target():
    if not (web.auth.ROOT/"credentials.json").is_file() or not (web.auth.ROOT/"ssh-enabled").is_file():
        return None
    iface=web.selected_interface()
    ips=web.addresses(iface)
    return (iface,ips[0]) if ips else None

def peer_allowed(peer,addr):
    return ipaddress.IPv4Address(peer) in addr.network

def publish(current):
    data={"ip":str(current[1].ip) if current else None,"updated":time.time()}
    tmp=STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data),encoding="ascii")
    tmp.chmod(0o644)
    tmp.replace(STATE)

def main():
    subprocess.run(["ssh-keygen","-A"],check=True)
    subprocess.run(["/usr/sbin/sshd","-t","-f",CONF],check=True)
    children=[]
    listener=None
    current=None
    while True:
        children=[p for p in children if p.poll() is None]
        try: wanted=target()
        except (OSError,ValueError,subprocess.SubprocessError): wanted=None
        if wanted!=current:
            if listener: listener.close()
            listener=None
            current=None
            # Stop the accepted sshd parent processes; systemd restart also
            # terminates the entire service cgroup. Never admit new peers on old NIC.
            for p in children:
                try: p.terminate()
                except ProcessLookupError: pass
            if wanted:
                try:
                    listener=listen(*wanted)
                    current=wanted
                except OSError as exc:
                    print("SSH bind failed:",exc,flush=True)
        publish(current)
        if listener is None:
            time.sleep(2)
            continue
        try: conn,peer=listener.accept()
        except socket.timeout: continue
        with conn:
            if len(children)>=MAX_CONNECTIONS or not peer_allowed(peer[0],current[1]):
                continue
            conn.setblocking(True)
            try:
                children.append(subprocess.Popen(["/usr/sbin/sshd","-i","-e","-f",CONF],stdin=conn,stdout=conn,close_fds=True))
            except OSError as exc:
                print("SSH launch failed:",exc,flush=True)

if __name__=="__main__":
    main()
