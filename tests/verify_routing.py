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

# Dedicated transit routing: local management remains on the original default.
from networking.cardinal_routing import LinuxWAN,normalize_wan
for name,addr in (("mgtest","10.99.0.1/24"),("lantest","10.88.0.1/24")):
    command("ip","link","add",name,"type","dummy")
    command("ip","addr","add",addr,"dev",name)
    command("ip","link","set",name,"up")
command("ip","-4","route","add","default","via","10.99.0.254","dev","mgtest")
lan={"name":"lantest","role":"LAN","address":"10.88.0.1/24"}
c=normalize_wan({"action":"wan-save","lan":"lantest","wan":"cardtest","gateway":"192.0.2.254"},{"lantest":lan,"cardtest":cfg})
w=LinuxWAN(command)
w.install(c)
w.check(c,True)
# This namespace was verified empty at entry; never change host forwarding.
Path("/proc/sys/net/ipv4/ip_forward").write_text("1\n")
def lookup(*args):return json.loads(command("ip","-j","-4","route","get",*args))[0]
assert lookup("203.0.113.8")["dev"]=="mgtest"
assert lookup("203.0.113.8","from","10.88.0.2","iif","lantest")["dev"]=="cardtest"
assert lookup("10.99.0.2","from","10.88.0.2","iif","lantest")["dev"]=="mgtest"
w.remove(c)
Path("/proc/sys/net/ipv4/ip_forward").write_text("0\n")
assert lookup("203.0.113.8")["dev"]=="mgtest"
assert not w.routes()
assert not any(x.get("priority") in (12000,12001,12002) for x in w.rules())
print("Dedicated WAN route selection and cleanup passed")
