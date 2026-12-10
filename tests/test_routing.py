import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from networking import cardinal_interface as n,cardinal_routing as r
from management import cardinal_management as w
from test_interface_runtime import Backend,CFG

REQ={"action":"route-add","name":"eth1","destination":"198.51.100.0/24","gateway":"192.0.2.254","metric":100}
WAN={**CFG,"role":"WAN"}
class Interfaces(Backend):
    def links(self):
        return [{"addr_info":[{"family":"inet","local":"10.0.0.2","prefixlen":24}]}]
    def management_ready(self):return True

class Routes:
    def __init__(self):self.live=[];self.fail=False;self.forward=False
    def rows(self):return self.live.copy()
    def forwarding_off(self):return not self.forward
    def add(self,c):
        if self.fail:raise ValueError("Injected failure")
        self.live.append({"dst":c["destination"],"gateway":c["gateway"],"dev":c["identity"]["name"],"metric":c["metric"],"protocol":242,"table":254})
    def remove(self,c):self.live=[x for x in self.live if not r.exact(x,c)]

class RouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.run=root/"run";self.run.mkdir()
        self.store=root/"state";self.store.mkdir()
        self.iface=Interfaces();self.engine=n.Engine(self.run,self.iface,persistent=self.store)
        self.engine.act(WAN);self.engine.act({"action":"commit"})
        self.routes=Routes();self.r=r.Routing(self.engine,n.atomic,self.routes)
    def test_create_remove_and_replay(self):
        self.r.change(REQ)
        self.assertIn(REQ["destination"],self.r.active)
        self.assertTrue(self.r.depends("eth1"))
        self.r.stop()
        self.assertEqual(self.routes.live,[])
        new=r.Routing(self.engine,n.atomic,self.routes);new.boot()
        self.assertIn(REQ["destination"],new.active)
        new.change({"action":"route-remove","destination":REQ["destination"]})
        self.assertFalse(new.depends("eth1"))
        self.assertEqual(self.routes.live,[])
    def test_reject_invalid(self):
        for v in ({"destination":"198.51.100.1/24"},{"destination":"127.0.0.0/8"},{"gateway":"192.0.2.1"},{"gateway":"192.0.3.1"},{"metric":True},{"metric":0},{"name":"eth0"},{"destination":"10.0.0.0/24"}):
            with self.assertRaises(ValueError):self.r.change({**REQ,**v})
        self.assertFalse(self.routes.live)
    def test_overlapping_foreign_route(self):
        foreign={"dst":"198.51.100.0/25","dev":"eth0","protocol":"static"}
        self.routes.live=[foreign]
        with self.assertRaises(ValueError):self.r.change(REQ)
        self.assertEqual(self.routes.live,[foreign])
    def test_fallback_default(self):
        mgmt={"dst":"default","dev":"eth0","gateway":"10.0.0.1","metric":100,"protocol":"dhcp"}
        self.routes.live=[mgmt]
        default={**REQ,"destination":"0.0.0.0/0","metric":42700}
        self.r.change(default)
        self.assertIn(default["destination"],self.r.active)
        self.assertEqual(self.routes.live[0],mgmt)
        self.r.stop();self.assertEqual(self.routes.live,[mgmt])
        self.routes.live=[{**mgmt,"metric":50000}]
        self.r.change({"action":"route-remove","destination":"0.0.0.0/0"})
        with self.assertRaises(ValueError):self.r.change(default)
        with self.assertRaises(ValueError):r.normalize(default,{**r.normalize(REQ,self.engine.desired["eth1"])["identity"],"role":"LAN"})
    def test_failure_retains_foreign(self):
        self.routes.fail=True
        with self.assertRaises(ValueError):self.r.change(REQ)
        self.assertFalse(self.r.saved)
        self.assertFalse(self.routes.live)
    def test_missing_route_not_automatically_readded(self):
        self.r.change(REQ);self.routes.live=[]
        self.r.last=0;self.r.tick()
        self.assertFalse(self.r.active)
        self.assertIn(REQ["destination"],self.r.errors)
        self.r.change({"action":"route-retry"})
        self.assertIn(REQ["destination"],self.r.active)
    def test_forwarding_or_identity_change(self):
        self.r.change(REQ)
        self.routes.forward=True;self.r.last=0;self.r.tick()
        self.assertFalse(self.routes.live)
        self.routes.forward=False;self.r.change({"action":"route-retry"})
        self.engine.state["committed"].clear();self.r.last=0;self.r.tick()
        self.assertFalse(self.routes.live)
        self.assertIn(REQ["destination"],self.r.saved)
    def test_pending_trial(self):
        self.engine.state["pending"]={"config":{}}
        with self.assertRaises(ValueError):self.r.change(REQ)
    def test_panel(self):
        self.r.change(REQ)
        state={"updated":__import__("time").time(),**self.r.status()}
        with patch.object(w.ROUTING_STATE.__class__,"read_text",return_value=__import__("json").dumps(state)),patch.object(w,"network_state",return_value={"pending":None,"committed":[self.engine.desired["eth1"]]}):
            p=w.routing_panel("csrf");self.assertIn("198.51.100.0/24",p);self.assertIn("Add and save",p);self.assertIn("42700",p)

class LinuxRouteTest(unittest.TestCase):
    def test_exact_and_commands(self):
        calls=[]
        backend=r.LinuxRoutes(lambda *args:calls.append(args) or "[]")
        c=r.normalize(REQ,{k:v for k,v in WAN.items() if k!="action"})
        backend.add(c);backend.remove(c)
        self.assertEqual(calls[0],("ip","-4","route","add","table","main","198.51.100.0/24","via","192.0.2.254","dev","eth1","proto","242","metric","100"))
        self.assertEqual(calls[1][3],"del")
        row={"dst":"198.51.100.0/24","gateway":"192.0.2.254","dev":"eth1","metric":100,"protocol":"242","table":"254"}
        self.assertTrue(r.exact(row,c));self.assertFalse(r.exact({**row,"protocol":"static"},c))
