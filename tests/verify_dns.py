#!/usr/bin/env python3
"""Real LAN DNS UDP/TCP, upstream source binding, WAN exclusion and expiry."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from networking.cardinal_dns import DNS
from networking.cardinal_interface import atomic

def cmd(*args):return sp.check_output(args,text=True,timeout=5)
def links():return json.loads(cmd("ip","-j","address","show"))
assert [x["ifname"] for x in links()]==["lo"],"Not isolated"
parent=os.readlink("/proc/self/ns/net")
children=[]
server=None
SERVER="""import socket,selectors,struct
sel=selectors.DefaultSelector()
for tcp in (False,True):
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM)
    s.bind(('198.51.100.2',53))
    if tcp:s.listen(5)
    sel.register(s,selectors.EVENT_READ,tcp)
print('ready',flush=True)
def exact(s,n):
    b=b''
    while len(b)<n:
        x=s.recv(n-len(b))
        if not x:raise OSError()
        b+=x
    return b
while True:
    for key,_ in sel.select(1):
        s=key.fileobj
        try:
            if key.data:
                c,p=s.accept();c.settimeout(2)
                with c:
                    q=exact(c,struct.unpack('!H',exact(c,2))[0])
                    a=q[:2]+bytes.fromhex('81800001000100000000')+q[12:]+bytes.fromhex('c00c000100010000003c0004')+socket.inet_aton(p[0])
                    c.sendall(struct.pack('!H',len(a))+a)
            else:
                q,p=s.recvfrom(4096)
                a=q[:2]+bytes.fromhex('81800001000100000000')+q[12:]+bytes.fromhex('c00c000100010000003c0004')+socket.inet_aton(p[0])
                s.sendto(a,p)
        except OSError:pass
"""
CLIENT="""import socket,struct,sys
tcp=sys.argv[1]=='tcp'
q=bytes.fromhex('123401000001000000000000')+b'\\x04test\\x07example\\x00\\x00\\x01\\x00\\x01'
s=socket.socket(socket.AF_INET,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM)
s.settimeout(2)
s.connect((sys.argv[2],53))
def exact(n):
    b=b''
    while len(b)<n:
        x=s.recv(n-len(b))
        if not x:raise OSError()
        b+=x
    return b
if tcp:
    s.sendall(struct.pack('!H',len(q))+q)
    a=exact(struct.unpack('!H',exact(2))[0])
else:s.send(q);a=s.recv(4096)
assert a[:2]==q[:2] and a[3]&15==0 and a[-4:]==socket.inet_aton('198.51.100.1'),a
print('ok')
"""
try:
    for k,sub in (("l","192.0.2"),("w","198.51.100")):
        p=sp.Popen(["unshare","--net","sleep","90"]);children.append(p)
        for _ in range(50):
            assert p.poll() is None
            if os.readlink(f"/proc/{p.pid}/ns/net")!=parent:break
            time.sleep(.05)
        else:raise RuntimeError("Client namespace not ready")
        cmd("ip","link","add","dns"+k,"type","veth","peer","name","c"+k)
        cmd("ip","link","set","c"+k,"netns",str(p.pid))
        cmd("ip","addr","add",sub+".1/24","dev","dns"+k)
        cmd("ip","link","set","dns"+k,"up")
        pre=("nsenter","-t",str(p.pid),"-n")
        cmd(*pre,"ip","addr","add",sub+".2/24","dev","c"+k)
        cmd(*pre,"ip","link","set","c"+k,"up")
        cmd(*pre,"ip","route","add","default","via",sub+".1")
    server=sp.Popen(["nsenter","-t",str(children[1].pid),"-n","python3","-c",SERVER],stdout=sp.PIPE,text=True)
    assert server.stdout.readline().strip()=="ready"
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);root.chmod(0o755)
        run=root/"run";run.mkdir(mode=0o755);state=root/"state";state.mkdir(mode=0o700)
        cfg={"lan":{"name":"dnsl","address":"192.0.2.1/24"},"wan":{"name":"dnsw","address":"198.51.100.1/24"},"gateway":"198.51.100.2"}
        u=SimpleNamespace(active=True,saved={"lan":cfg["lan"],"wan":{"name":"dnsw"}},candidate=lambda:(cfg,[1,2]))
        dyn=SimpleNamespace(lease={"dns":["198.51.100.2"],"expires":time.monotonic()+80})
        engine=SimpleNamespace(root=run,persistent=state,backend=SimpleNamespace(links=links))
        dns=DNS(engine,atomic,u,dyn)
        before=Path("/etc/resolv.conf").read_bytes()
        routes=cmd("ip","-j","-4","route","show","table","all")
        def wait_ready():
            end=time.monotonic()+8
            while not dns.ready and time.monotonic()<end:dns.tick();time.sleep(.1)
            assert dns.ready,dns.message
        def ask(index,proto,target):
            return sp.run(["nsenter","-t",str(children[index].pid),"-n","python3","-c",CLIENT,proto,target],capture_output=True,text=True,timeout=5)
        try:
            dns.change({"action":"dns-save","mode":"auto","servers":[]})
            wait_ready()
            assert dns.proc and Path(f"/proc/{dns.proc.pid}/status").read_text().split("Uid:")[1].split()[0]!="0"
            for proto in ("udp","tcp"):
                dns.tick()
                r=ask(0,proto,"192.0.2.1")
                assert r.returncode==0,(proto,r.stdout,r.stderr)
                assert ask(1,proto,"192.0.2.1").returncode!=0,"WAN must not reach LAN listener"
            dns.change({"action":"dns-probe"})
            end=time.monotonic()+8
            while dns.probe and time.monotonic()<end:dns.tick();time.sleep(.1)
            assert dns.probe_result and dns.probe_result["reachable"]
            dns.change({"action":"dns-save","mode":"static","servers":["198.51.100.2"]})
            wait_ready()
            assert ask(0,"udp","192.0.2.1").returncode==0
            dns.beat.write_text(str(time.monotonic()-1))
            dns.proc.wait(timeout=3)
            assert ask(0,"tcp","192.0.2.1").returncode!=0
            dns.tick();assert not dns.ready
            u.active=False;dns.tick();assert not dns.ready
            dns.change({"action":"dns-disable"})
            assert routes==cmd("ip","-j","-4","route","show","table","all")
            assert before==Path("/etc/resolv.conf").read_bytes()
        finally:dns.stop();dns.stop_probe()
    print("Isolated DNS UDP/TCP, WAN exclusion, upstream source and expiry passed")
finally:
    if server:server.terminate();server.wait(timeout=5)
    for p in children:p.terminate();p.wait(timeout=5)
