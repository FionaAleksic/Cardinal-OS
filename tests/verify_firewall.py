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
    # Check all supported protocol/action syntax too.
    n.install([{**rule,"protocol":"tcp","port":"80-81","verdict":"reject"},{**rule,"id":"bbbbbbbbbbbb","protocol":"udp","port":"53"}])
    print("Isolated nftables packet tests passed")
finally:
    n.forward(False)
    for p in children:
        p.terminate();p.wait(timeout=5)
