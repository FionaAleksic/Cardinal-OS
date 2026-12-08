import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location("bastion_web",Path(__file__).resolve().parents[1]/"profiles/bastion-f200/web.py")
web=importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)

class BastionWebTest(unittest.TestCase):
    def setUp(self):
        self.data={"cpu":21.5,"memory":40,"disk":10,"interfaces":[{"ifname":"eth0","flags":["LOWER_UP"],"addr_info":[{"family":"inet","local":"192.0.2.1","prefixlen":24}],"rx_bytes":500,"tx_bytes":100}],"routes":[{"dst":"default","dev":"eth0","gateway":"192.0.2.254"}]}
    def render(self,path):
        return web.render(path,"0.1.9-dev","<host>","192.0.2.1","eth0","1h",self.data)
    def test_dashboard(self):
        s=self.render("/")
        for x in ("BASTION F 200","21.5%","192.0.2.1","eth0","&lt;host&gt;","Not implemented","500"):
            self.assertIn(x,s)
        self.assertNotIn("<host>",s)
    def test_every_navigation_entry(self):
        for s,groups in web.NAV.items():
            for g,pages in groups.items():
                for p,tabs in pages.items():
                    for t in tabs:
                        path=web.html.unescape(web.href(s,g,p,t))
                        self.assertEqual(web.route(path),(s,g,p,t))
                        self.assertIn("<!doctype html>",self.render(path))
    def test_invalid_route(self):
        for path in ("/etc/passwd","/ui?section=bogus","/ui?section=Monitor&section=Dashboard","/ui?x=1"):
            with self.assertRaises(ValueError): self.render(path)
    def test_config_readonly(self):
        s=self.render("/ui?section=Configuration&group=Network&page=Interface&tab=Ethernet")
        self.assertIn("button disabled",s)
        self.assertIn("192.0.2.1/24",s)
    def test_unknown_data(self):
        self.data={"interfaces":None,"routes":None}
        self.assertIn("Unavailable",self.render("/"))
