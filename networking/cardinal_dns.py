#!/usr/bin/env python3
"""Bounded LAN-only DNS forwarding over an explicitly selected on-link IPv4 WAN."""
import ipaddress as ip
import json
import os
from pathlib import Path
import selectors
import socket
import struct
import subprocess
import sys
import threading
import time

def question(data,reply=False):
    if not 12<=len(data)<=65535:raise ValueError("Invalid DNS length")
    ident,flags,qd,an,ns,ar=struct.unpack_from("!6H",data)
    if bool(flags&0x8000)!=reply or flags&0x7800 or qd!=1 or (not reply and (an or ns)):raise ValueError("Unsupported DNS message")
    pos=12;labels=[]
    while True:
        if pos>=len(data):raise ValueError("Truncated DNS name")
        n=data[pos];pos+=1
        if n==0:break
        if n>63 or pos+n>len(data) or pos+n-12>254:raise ValueError("Invalid DNS question")
        labels.append(data[pos:pos+n].lower());pos+=n
    if pos+4>len(data):raise ValueError("Truncated DNS question")
    return ident,tuple(labels),data[pos:pos+4],pos+4

def response_ok(query,answer):
    return question(query)[:3]==question(answer,True)[:3]

def failure(query):
    ident,_,_,end=question(query)
    flags=0x8002|(struct.unpack_from("!H",query,2)[0]&0x0100)
    return struct.pack("!6H",ident,flags,1,0,0,0)+query[12:end]

def allowed_servers(values,address,local):
    if not isinstance(values,list) or not 1<=len(values)<=3:raise ValueError("Specify 1 to 3 IPv4 DNS servers")
    net=ip.IPv4Interface(address)
    out=[]
    for value in values:
        if not isinstance(value,str):raise ValueError("Invalid DNS server")
        a=ip.IPv4Address(value)
        if not net.network.network_address<a<net.network.broadcast_address or a==net.ip or str(a) in local or a.is_loopback or a.is_multicast or a.is_link_local or a.is_reserved:raise ValueError("DNS server must be a non-local on-link WAN host")
        if str(a) in out:raise ValueError("Duplicate DNS server")
        out.append(str(a))
    return out

def exact(sock,n,deadline):
    result=bytearray()
    while len(result)<n:
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError("DNS timeout")
        sock.settimeout(remaining)
        b=sock.recv(n-len(result))
        if not b:raise OSError("DNS connection closed")
        result.extend(b)
    return bytes(result)

def bind_device(sock,name):
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,name.encode()+b"\0")

def forward(query,tcp,cfg):
    question(query)
    for address in cfg["servers"]:
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as s:
                bind_device(s,cfg["wan"]["name"])
                s.bind((cfg["wan"]["address"].split("/")[0],0));s.settimeout(1.5)
                s.connect((address,53))
                if tcp:
                    deadline=time.monotonic()+2
                    s.sendall(struct.pack("!H",len(query))+query)
                    length=struct.unpack("!H",exact(s,2,deadline))[0]
                    answer=exact(s,length,deadline)
                else:
                    s.send(query);answer=s.recv(4097)
                    if len(answer)>4096:raise ValueError("Oversize UDP response")
                if response_ok(query,answer):return answer
        except (OSError,ValueError):continue
    return failure(query)

def serve(cfg,heartbeat):
    import pwd
    net=ip.IPv4Interface(cfg["lan"]["address"]);network=net.network
    listeners=[]
    sel=selectors.DefaultSelector()
    try:
        for tcp in (False,True):
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM)
            listeners.append(s)
            if tcp:s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            bind_device(s,cfg["lan"]["name"]);s.bind((str(net.ip),53))
            if tcp:s.listen(8)
            s.setblocking(False);sel.register(s,selectors.EVENT_READ,tcp)
        # Bind privileged sockets first, then irrevocably drop root.
        user=pwd.getpwnam("nobody")
        os.setgroups([]);os.setgid(user.pw_gid);os.setuid(user.pw_uid)
        os.umask(0o077)
        def alive():
            try:
                raw=heartbeat.read_text()
                return 0<float(raw)-time.monotonic()<=12
            except (OSError,ValueError):return False
        # The parent reads readiness over stdout, never from a writable file.
        print("ready",flush=True)
        slots=threading.BoundedSemaphore(8)
        def worker(listener,tcp,peer,conn,data):
            try:
                if not alive():return
                if tcp:
                    deadline=time.monotonic()+3
                    length=struct.unpack("!H",exact(conn,2,deadline))[0]
                    data=exact(conn,length,deadline)
                if not tcp and len(data)>4096:return
                answer=forward(data,tcp,cfg)
                if not alive():return
                if tcp:
                    conn.settimeout(2);conn.sendall(struct.pack("!H",len(answer))+answer)
                else:listener.sendto(answer,peer)
            except (OSError,ValueError):pass
            finally:
                if conn:conn.close()
                slots.release()
        window=time.monotonic();count=0
        while alive():
            for key,_ in sel.select(.5):
                s=key.fileobj;tcp=key.data;conn=None;data=None
                try:
                    if tcp:conn,peer=s.accept()
                    else:data,peer=s.recvfrom(4097)
                    addr=ip.IPv4Address(peer[0])
                    now=time.monotonic()
                    if now-window>=1:window=now;count=0
                    if addr not in network or addr in (net.ip,network.network_address,network.broadcast_address) or count>=40 or not slots.acquire(False):
                        if conn:conn.close()
                        continue
                    count+=1
                    try:threading.Thread(target=worker,args=(s,tcp,peer,conn,data),daemon=True).start()
                    except Exception:
                        slots.release()
                        if conn:conn.close()
                except OSError:
                    if conn:conn.close()
    finally:
        sel.close()
        for s in listeners:s.close()

class DNS:
    def __init__(self,engine,atomic,uplink,dynamic):
        self.engine=engine;self.atomic=atomic;self.uplink=uplink;self.dynamic=dynamic
        self.path=engine.persistent/"dns-forwarder.json";self.beat=engine.root/"dns-heartbeat"
        self.saved=json.loads(self.path.read_text()) if self.path.exists() else None
        self.proc=None;self.cfg=None;self.last=0;self.message="DNS disabled";self.ready=False
        self.probe=None;self.probe_result=None;self.probe_started=0;self.probe_identity=None
    def candidate(self):
        if not self.saved or not self.uplink.active:raise ValueError("Enable dynamic uplink first")
        if self.saved["uplink"]!=self.uplink.saved:raise ValueError("DNS uplink identity changed; save DNS settings again")
        c,_=self.uplink.candidate()
        local={a["local"] for l in self.engine.backend.links() for a in l.get("addr_info",[]) if a.get("family")=="inet"}
        values=self.dynamic.lease.get("dns",[])[:3] if self.saved["mode"]=="auto" else self.saved["servers"]
        servers=allowed_servers(values,c["wan"]["address"],local)
        return {"lan":c["lan"],"wan":c["wan"],"servers":servers}
    def heartbeat(self):
        # A stale worker cannot answer after the short monotonic deadline.
        import tempfile
        end=min(time.monotonic()+10,self.dynamic.lease["expires"])
        fd,p=tempfile.mkstemp(dir=self.beat.parent)
        try:
            with os.fdopen(fd,"w") as f:f.write(str(end))
            os.chmod(p,0o644);os.replace(p,self.beat)
        finally:
            if os.path.exists(p):os.unlink(p)
    def stop(self):
        self.beat.unlink(missing_ok=True)
        if self.proc:
            if self.proc.poll() is None:self.proc.kill();self.proc.wait(timeout=3)
            if self.proc.stdout:self.proc.stdout.close()
            self.proc=None
        self.cfg=None;self.ready=False
    def start(self,c):
        self.stop();self.heartbeat()
        self.proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--serve",json.dumps(c),str(self.beat)],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.cfg=c;self.ready=False;self.last=time.monotonic()
        self.message="DNS listener starting"
    def tick(self):
        self.tick_probe()
        if not self.saved:return
        try:
            c=self.candidate()
            if self.proc and self.proc.poll() is not None:raise ValueError("DNS listener exited; check port 53 and privileges")
            if c!=self.cfg:
                if self.proc:self.stop()
                if time.monotonic()-self.last<5:return
                self.start(c)
            if self.proc:
                self.heartbeat()
                if not self.ready:
                    with selectors.DefaultSelector() as sel:
                        sel.register(self.proc.stdout,selectors.EVENT_READ)
                        if sel.select(0):
                            if self.proc.stdout.readline().strip()!=b"ready":raise ValueError("DNS listener failed")
                            self.ready=True
                    if not self.ready and time.monotonic()-self.last>5:raise ValueError("DNS startup timeout")
                self.message="DNS forwarding active" if self.ready else "DNS listener starting"
        except Exception as exc:
            self.stop();self.last=time.monotonic();self.message=str(exc)[:160]
    def change(self,req):
        op=req.get("action")
        if op=="dns-save":
            if set(req)!={"action","mode","servers"} or req["mode"] not in ("auto","static") or not isinstance(req["servers"],list):raise ValueError("Invalid DNS settings")
            if not self.uplink.saved:raise ValueError("Configure dynamic uplink first")
            if req["mode"]=="auto":
                if req["servers"]:raise ValueError("Automatic mode requires empty manual list")
            else:
                if not self.uplink.active:raise ValueError("Active WAN required for static DNS validation")
                c,_=self.uplink.candidate()
                local={a["local"] for l in self.engine.backend.links() for a in l.get("addr_info",[]) if a.get("family")=="inet"}
                allowed_servers(req["servers"],c["wan"]["address"],local)
            new={"mode":req["mode"],"servers":req["servers"],"uplink":json.loads(json.dumps(self.uplink.saved))}
            self.stop();self.atomic(self.path,new);self.saved=new;self.last=0;self.tick()
        elif op=="dns-disable":
            if set(req)!={"action"}:raise ValueError("Invalid disable request")
            self.stop();self.atomic(self.path,None);self.saved=None;self.message="DNS disabled"
        elif op=="dns-probe":
            if set(req)!={"action"} or self.probe or time.monotonic()-self.probe_started<10:raise ValueError("Wait before probing again")
            if not self.uplink.active:raise ValueError("Active dynamic uplink required")
            c,_=self.uplink.candidate()
            self.probe_identity=c;self.probe_result=None;self.probe_started=time.monotonic()
            self.probe=subprocess.Popen(["ping","-4","-n","-I",c["wan"]["name"],"-c","2","-W","2",c["gateway"]],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        else:raise ValueError("Unknown DNS operation")
    def tick_probe(self):
        if self.probe:
            try:
                if not self.uplink.active:raise ValueError("Uplink inactive")
                c,_=self.uplink.candidate()
                if c!=self.probe_identity:raise ValueError("WAN changed")
                rc=self.probe.poll()
                if rc is not None:
                    self.probe_result={"gateway":c["gateway"],"reachable":rc==0,"at":time.time()};self.probe=None
                elif time.monotonic()-self.probe_started>8:raise ValueError("Gateway check timed out")
            except Exception:
                self.stop_probe()
        elif self.probe_result:
            try:
                if not self.uplink.active:raise ValueError("Uplink inactive")
                c,_=self.uplink.candidate()
                if c!=self.probe_identity:self.probe_result=None
            except Exception:self.probe_result=None
    def stop_probe(self):
        if self.probe:
            if self.probe.poll() is None:self.probe.kill();self.probe.wait(timeout=3)
            self.probe=None
        self.probe_result=None
    def status(self):
        return {"saved":self.saved,"active":self.ready,"message":self.message,"listen":self.cfg["lan"]["address"].split("/")[0] if self.ready else None,"servers":self.cfg["servers"] if self.ready else [],"probe_running":self.probe is not None,"probe":self.probe_result}

if __name__=="__main__":
    if len(sys.argv)!=4 or sys.argv[1]!="--serve":raise SystemExit(2)
    serve(json.loads(sys.argv[2]),Path(sys.argv[3]))
