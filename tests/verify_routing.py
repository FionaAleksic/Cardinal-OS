#!/usr/bin/env python3
"""Real iproute2 smoke test. Run only inside a new, empty network namespace."""
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from networking.cardinal_routing import LinuxRoutes,normalize,exact,DEFAULT_METRIC

def command(*args):return subprocess.check_output(args,text=True,timeout=5)
links=json.loads(command("ip","-j","link","show"))
assert [x["ifname"] for x in links]==["lo"],"Refusing non-isolated namespace"
command("ip","link","add","cardtest","type","dummy")
command("ip","addr","add","192.0.2.1/24","dev","cardtest")
command("ip","link","set","cardtest","up")
b=LinuxRoutes(command)
cfg={"name":"cardtest","mac":"02:00:00:00:00:01","role":"WAN","address":"192.0.2.1/24","mtu":1500}
for destination,metric in (("198.51.100.0/24",100),("0.0.0.0/0",DEFAULT_METRIC)):
    r=normalize({"action":"route-add","name":"cardtest","destination":destination,"gateway":"192.0.2.254","metric":metric},cfg)
    b.add(r)
    rows=b.rows()
    assert any(exact(x,r) for x in rows),rows
    b.remove(r)
    assert not any(exact(x,r) for x in b.rows())
print("Isolated Linux IPv4 static route and default route smoke tests passed")
