#!/usr/bin/env python3
"""Real nftables test in an isolated router namespace with two isolated clients."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from networking.cardinal_firewall import Nft,normalize
def cmd(*args):
    return sp.check_output(args,text=True,timeout=5)
assert [x["ifname"] for x in json.loads(cmd("ip","-j","link","show"))]==["lo"],"Not isolated"
router_ns=os.readlink("/proc/self/ns/net")
children=[]
n=Nft()
try:
    for k,sub in (("a","192.0.2"),("b","198.51.100")):
        proc=sp.Popen(["unshare","--net","sleep","90"]);children.append(proc)
        for _ in range(50):
            if proc.poll() is not None:raise RuntimeError("Client namespace failed")
            if os.readlink(f"/proc/{proc.pid}/ns/net")!=router_ns:break
            time.sleep(.05)
        else:raise RuntimeError("Namespace not ready")
        cmd("ip","link","add","r"+k,"type","veth","peer","name","c"+k)
        cmd("ip","link","set","c"+k,"netns",str(proc.pid))
        cmd("ip","addr","add",sub+".1/24","dev","r"+k)
        cmd("ip","link","set","r"+k,"up")
        pre=("nsenter","-t",str(proc.pid),"-n")
        cmd(*pre,"ip","addr","add",sub+".2/24","dev","c"+k)
        cmd(*pre,"ip","link","set","c"+k,"up")
        cmd(*pre,"ip","route","add","default","via",sub+".1")
    ping_id=1000
    def ping(index,target):
        global ping_id
        ping_id+=1
        return sp.run(["nsenter","-t",str(children[index].pid),"-n","ping","-e",str(ping_id),"-c","1","-W","1",target],capture_output=True,timeout=4).returncode==0
    links=json.loads(cmd("ip","-j","link","show"))
    indices=[x["ifindex"] for x in links if x["ifname"] in ("ra","rb")]
    interfaces={"ra":{"name":"ra"},"rb":{"name":"rb"}}
    base={"action":"fw-add","source":"ra","destination":"rb","src":"192.0.2.0/24","dst":"198.51.100.0/24","protocol":"icmp","port":"","verdict":"allow","log":True}
    rule={**normalize(base,interfaces),"id":"123456789abc"}
    # Even with kernel forwarding on, empty gate/default drop must block.
    n.install([]);n.forward(True)
    assert not ping(0,"198.51.100.2")
    n.install([rule]);n.refresh(indices)
    assert ping(0,"198.51.100.2"),"Allowed flow failed"
    assert not ping(1,"192.0.2.2"),"Unsolicited reverse flow allowed"
    assert n.counters()[rule["id"]]["packets"]>=1
    # Gate expiry blocks even established traffic without a user-space refresh.
    time.sleep(13)
    assert not ping(0,"198.51.100.2"),"Expired gate failed open"
    n.refresh(indices)
    deny={**rule,"id":"abcdef123456","verdict":"deny"}
    n.install([deny,rule]);n.refresh(indices)
    assert not ping(0,"198.51.100.2"),"First match deny failed"
    n.install([{**deny,"enabled":False},rule]);n.refresh(indices)
    assert ping(0,"198.51.100.2"),"Disabled deny still matched a fresh flow"
    assert deny["id"] not in n.counters()
    n.install([{**rule,"enabled":False}]);n.refresh(indices)
    assert not ping(0,"198.51.100.2"),"Disabled allow passed a fresh flow"
    assert rule["id"] not in n.counters()
    n.install([rule]);n.refresh(indices)
    assert ping(0,"198.51.100.2"),"Fresh flow blocked after re-enabling rule"
    # Check all supported protocol/action syntax too.
    n.install([{**rule,"protocol":"tcp","port":"80-81","verdict":"reject"},{**rule,"id":"bbbbbbbbbbbb","protocol":"udp","port":"53"}])
    print("Isolated nftables packet tests passed")
    from networking.cardinal_firewall import Zones,Firewall
    from networking.cardinal_interface import atomic
    import tempfile
    from types import SimpleNamespace
    n.forward(False)
    with tempfile.TemporaryDirectory() as tmp:
        configs={"ra":{"name":"ra","role":"LAN"},"rb":{"name":"rb","role":"DMZ"}}
        engine=SimpleNamespace(persistent=Path(tmp),desired=configs,state={"committed":{k:{"config":v} for k,v in configs.items()},"pending":None},verify=lambda c:None)
        z=Zones(engine,atomic);fw=Firewall(engine,atomic,n)
        z.change({"action":"zone-add","zone":"Office"})
        z.change({"action":"zone-assign","zone":"Office","name":"ra"})
        fw.append_zone_rules({**base,"action":"zone-rule-add","source":"Office","destination":"DMZ"},z)
        assert not fw.saved["enabled"]
        n.install(fw.saved["rules"]);n.refresh(indices);n.forward(True)
        assert ping(0,"198.51.100.2")
        assert not ping(1,"192.0.2.2")
        n.forward(False)
    print("Zone expansion and real nftables packet test passed")
    from networking.cardinal_nat import normalize as nat_normalize,compile_nat
    ifs={"ra":{"name":"ra","role":"LAN","address":"192.0.2.1/24"},"rb":{"name":"rb","role":"WAN","address":"198.51.100.1/24"}}
    src={"action":"nat-add","mode":"masquerade","lan":"ra","wan":"rb","network":"192.0.2.0/24"}
    dst={"action":"nat-add","mode":"dnat","lan":"ra","wan":"rb","network":"198.51.100.0/24","protocol":"tcp","external":8443,"target":"192.0.2.2","internal":8080}
    out={**nat_normalize(src,ifs),"id":"111111111111"}
    inbound={**nat_normalize(dst,ifs),"id":"222222222222"}
    allow_out={**rule,"protocol":"tcp","port":"8080","log":False}
    allow_in={**allow_out,"id":"333333333333","source":{"name":"rb"},"destination":{"name":"ra"},"src":"198.51.100.0/24","dst":"192.0.2.0/24"}
    def exchange(server,client,target,port,expected,listen=8080):
        script="import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('0.0.0.0',"+str(listen)+")); s.listen(); s.settimeout(4); print('ready',flush=True); c,a=s.accept(); c.sendall(a[0].encode()); c.close(); s.close()"
        proc=sp.Popen(["nsenter","-t",str(children[server].pid),"-n","python3","-c",script],stdout=sp.PIPE,text=True)
        try:
            assert proc.stdout.readline().strip()=="ready"
            script="import socket; s=socket.create_connection(("+repr(target)+","+str(port)+"),timeout=2); print(s.recv(64).decode()); s.close()"
            res=sp.run(["nsenter","-t",str(children[client].pid),"-n","python3","-c",script],capture_output=True,text=True,timeout=4)
            if expected is None:assert res.returncode!=0,"Unexpected forwarded connection"
            else:assert res.returncode==0 and res.stdout.strip()==expected,(res.stdout,res.stderr)
        finally:
            proc.terminate();proc.wait(timeout=5)
    # The preceding zone test intentionally leaves forwarding disabled.
    # Initialize NAT independently: install policy, open the gate, then forward.
    n.forward(False)
    n.install([allow_out,allow_in],compile_nat([out,inbound]));n.refresh(indices)
    n.forward(True)
    assert Path("/proc/sys/net/ipv4/ip_forward").read_text().strip()=="1"
    exchange(1,0,"198.51.100.2",8080,"198.51.100.1")
    exchange(0,1,"198.51.100.1",8443,"198.51.100.2")
    n.install([allow_out],compile_nat([out,{**inbound,"external":8444}]));n.refresh(indices)
    exchange(0,1,"198.51.100.1",8444,None)
    assert n.counters("cnat_")["222222222222"]["packets"]>=1
    n.install([allow_out],compile_nat([{**out,"mode":"snat"}]));n.refresh(indices)
    exchange(1,0,"198.51.100.2",8080,"198.51.100.1")
    print("Isolated nftables NAT packet tests passed")
    # Real traffic through concrete rules created from named policy objects.
    import tempfile
    from networking.cardinal_firewall import PolicyObjects
    from networking.cardinal_interface import atomic
    with tempfile.TemporaryDirectory() as tmp:
        objects=PolicyObjects(Path(tmp)/"objects.json",atomic)
        for name,kind,value in (("Client","host","192.0.2.2"),("Server","host","198.51.100.2"),("HTTP","tcp","8080"),("Apps","service-group","HTTP")):
            objects.change({"action":"object-save","name":name,"kind":kind,"value":value},[])
        expanded=objects.expand({"action":"object-rule-add","source":"ra","destination":"rb","src":"Client","dst":"Server","service":"Apps","verdict":"allow","log":False},ifs,32)
        rules=[{**r,"id":"444444444444"} for r in expanded]
        n.forward(False);n.install(rules);n.refresh(indices);n.forward(True)
        exchange(1,0,"198.51.100.2",8080,"192.0.2.2")
        exchange(1,0,"198.51.100.2",8081,None,listen=8081)
        assert n.counters()["444444444444"]["packets"]>=1
        n.forward(False)
    print("Object policy real TCP allow and deny test passed")
    # Exercise the actual dynamic transit controller in the same isolated
    # router namespace, with a synthetic lease (DHCP ACK/renewal is tested
    # separately by verify_dynamic_wan.py).
    import tempfile
    from types import SimpleNamespace
    from networking.cardinal_routing import DynamicTransit,DynamicLinux,LinuxWAN
    from networking.cardinal_interface import atomic
    n.forward(False)
    for iface in ("ra","rb"):
        Path("/proc/sys/net/ipv6/conf",iface,"disable_ipv6").write_text("1")
    for iface in ("all","rb"):
        Path("/proc/sys/net/ipv4/conf",iface,"rp_filter").write_text("0")
    cmd("ip","link","add","mgdyn","type","dummy")
    cmd("ip","addr","add","10.77.0.1/24","dev","mgdyn")
    cmd("ip","link","set","mgdyn","up")
    cmd("ip","route","add","default","via","10.77.0.254","dev","mgdyn")
    upstream=("nsenter","-t",str(children[1].pid),"-n")
    cmd(*upstream,"ip","addr","add","203.0.113.8/32","dev","lo")
    def observed_links():return json.loads(cmd("ip","-j","-d","address","show"))
    def identity(c):
        link=next(x for x in observed_links() if x["ifname"]==c["name"])
        assert link["address"]==c["mac"]
        return link
    lan={**ifs["ra"],"mac":next(x["address"] for x in observed_links() if x["ifname"]=="ra")}
    ident={"name":"rb","mac":next(x["address"] for x in observed_links() if x["ifname"]=="rb")}
    net=SimpleNamespace(management_ready=lambda:True,identity=identity,physical=lambda x:True,links=observed_links,routes=lambda:json.loads(cmd("ip","-j","-4","route","show","table","all")))
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        engine=SimpleNamespace(root=run,persistent=state,desired={"ra":lan},state={"committed":{"ra":{"config":lan}},"pending":None},backend=net,verify=lambda c:None)
        d=SimpleNamespace(saved=ident,lease={"address":"198.51.100.1/24","routers":["198.51.100.2"],"expires":time.monotonic()+120},proc=object(),clock=time.monotonic,backend=DynamicLinux(engine,cmd))
        u=DynamicTransit(engine,atomic,d,LinuxWAN(cmd),n)
        try:
            u.change({"action":"uplink-enable","lan":"ra"})
            assert u.active,u.message
            d.backend.check(ident,d.lease["address"])
            def route(*args):return json.loads(cmd("ip","-j","-4","route","get",*args))[0]["dev"]
            assert route("203.0.113.8")=="mgdyn"
            assert route("203.0.113.8","from","192.0.2.2","iif","ra")=="rb"
            exchange(1,0,"203.0.113.8",8080,"198.51.100.1")
            exchange(0,1,"192.0.2.2",8080,None)
            # Simulated lease address change must remove old policy before mutation.
            d.before_change()
            assert not u.active and not u.routes.routes()
            cmd("ip","addr","del","198.51.100.1/24","dev","rb")
            cmd("ip","addr","add","198.51.100.10/24","dev","rb")
            d.lease={**d.lease,"address":"198.51.100.10/24"}
            u.tick()
            assert u.active,u.message
            exchange(1,0,"203.0.113.8",8080,"198.51.100.10")
            d.before_change();d.lease=None;u.tick()
            assert not u.active and not u.routes.routes()
            assert route("203.0.113.8")=="mgdyn"
            assert Path("/proc/sys/net/ipv4/ip_forward").read_text().strip()=="0"
        finally:u.stop()
    print("Dynamic outbound routing, masquerade, inbound denial and lease-change cleanup passed")
finally:
    n.forward(False)
    for p in children:
        p.terminate();p.wait(timeout=5)
