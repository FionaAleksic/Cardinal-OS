import tempfile
from pathlib import Path
import unittest
from networking import cardinal_routing as r
from unittest.mock import Mock

OFFER="""eth2: offered 198.51.100.20
new_ip_address='198.51.100.20'
new_subnet_cidr='24'
new_routers='198.51.100.254'
new_domain_name_servers='192.0.2.53 192.0.2.54'
new_dhcp_lease_time='3600'
new_dhcp_server_identifier='198.51.100.254'
"""
class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Mock();self.w.saved={"lan":{"name":"eth1"},"wan":{"name":"eth2"},"gateway":"198.51.100.254"}
        self.now=100;self.p=Mock();self.p.poll.return_value=None
        self.args=[]
        def runner(args,out):
            self.args=args;out.write(OFFER.encode());out.flush();return self.p
        self.d=r.WANDiagnostics(self.w,Path(self.tmp.name),runner,lambda:self.now)
        self.addCleanup(self.d.stop)
    def test_offer(self):
        result=r.parse_offer(OFFER)
        self.assertEqual(result["address"],"198.51.100.20/24")
        self.assertEqual(result["routers"],["198.51.100.254"])
        self.assertEqual(len(result["dns"]),2)
        self.assertEqual(result["lease"],3600)
    def test_offer_rejected(self):
        for text in (OFFER.replace("198.51.100.20","127.0.0.1"),OFFER.replace("new_subnet_cidr='24'","new_subnet_cidr='99'"),OFFER+"\nnew_ip_address=198.51.100.21",OFFER.replace("3600","0"),OFFER.replace("192.0.2.53","invalid")):
            with self.assertRaises((ValueError,KeyError)):r.parse_offer(text)
    def test_discover(self):
        self.d.start({"action":"wan-discover"})
        self.assertIn("-T",self.args);self.assertEqual(self.args[-1],"eth2")
        self.assertTrue(self.d.status()["running"])
        self.p.poll.return_value=0;self.d.tick()
        self.assertFalse(self.d.status()["running"])
        self.assertEqual(self.d.result["address"],"198.51.100.20/24")
        self.assertEqual(self.w.saved["gateway"],"198.51.100.254")
    def test_probe(self):
        self.d.start({"action":"wan-probe"})
        self.assertEqual(self.args,["ping","-4","-n","-I","eth2","-c","2","-W","2","198.51.100.254"])
        self.p.poll.return_value=1;self.d.tick()
        self.assertFalse(self.d.result["reachable"])
    def test_timeout_and_rate_limit(self):
        self.d.start({"action":"wan-discover"})
        with self.assertRaises(ValueError):self.d.start({"action":"wan-discover"})
        self.now+=19;self.d.tick()
        self.p.kill.assert_called_once()
        self.assertIsNone(self.d.result);self.assertIn("timed out",self.d.message)
    def test_identity_change(self):
        self.d.start({"action":"wan-probe"})
        self.w.saved=None;self.d.tick()
        self.assertIsNone(self.d.result)
        self.assertIn("changed",self.d.message)
    def test_unhealthy_wan(self):
        self.w.health.side_effect=ValueError("not active")
        with self.assertRaises(ValueError):self.d.start({"action":"wan-probe"})
