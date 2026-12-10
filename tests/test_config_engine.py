import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from management import cardinal_management as w

SAMPLE=(b"! model: USG FLEX 200\r\n! firmware version: 5.39(ABUI.1)\r\n!\r\n"
 b"interface-name ge1 lab\r\n!\r\ninterface lab\r\n ip address 192.0.2.1 255.255.255.0\r\n ip dhcp-pool LAB\r\n!\r\n"
 b"interface vlan10\r\n port lab\r\n vlan-id 10\r\n shutdown\r\n!\r\ninterface lab_ppp\r\n shutdown\r\n!\r\n"
 b"ip dhcp pool LAB\r\n network 192.0.2.0 255.255.255.0\r\n!\r\n"
 b"address-object HOST 192.0.2.2\r\naddress-object NET 192.0.2.0/24\r\naddress-object LINK interface-ip lab\r\n!\r\n"
 b"object-group address GROUP\r\n address-object HOST\r\n address-object MISSING\r\n!\r\n"
 b"service-object HTTPS tcp eq 443\r\nservice-object DNS udp range 53 53\r\nservice-object PING icmp echo\r\n!\r\n"
 b"object-group service WEB\r\n service-object HTTPS\r\n!\r\nzone LAN\r\n interface lab\r\n!\r\n"
 b"secure-policy 1\r\n no activate\r\n name TEST\r\n from LAN\r\n sourceip GROUP\r\n service WEB\r\n action deny\r\n!\r\n"
 b"secure-policy default-rule action deny log\r\n!\r\nsecure-policy6 1\r\n action deny\r\n!\r\n"
 b"ip route 198.51.100.0 255.255.255.0 192.0.2.254 2\r\n!\r\npolicy 1\r\n source HOST\r\n service HTTPS\r\n!\r\n"
 b"ip virtual-server WEB interface lab original-ip HOST map-to NET\r\n!\r\nhostname example\r\n!\r\n"
 b"username admin encrypted-password FAKE_SECRET user-type admin\r\n!\r\nunknown-vendor-command preserve-this\r\n!\r\n")

class DraftTest(unittest.TestCase):
    def test_parser(self):
        m=w.draft_model(SAMPLE)
        records=m["records"]
        for k in ("address","address-group","service","service-group","zone","port","interface","vlan","ppp","dhcp","route","policy-route","nat","firewall","firewall6","hostname"):
            self.assertTrue(any(r["kind"]==k for r in records),k)
        r=next(r for r in records if r["kind"]=="firewall" and r["name"]=="1")
        self.assertIn("no activate",r["fields"])
        self.assertEqual(r["fields"]["action"],["deny"])
        self.assertEqual(next(r for r in records if r["kind"]=="address-group")["fields"]["address-object"],["HOST","MISSING"])
        self.assertTrue(any(v["reference"]=="MISSING" for v in m["warnings"]))
        self.assertNotIn("FAKE_SECRET",str(m))
        self.assertGreater(m["opaque_lines"],0)
    def test_revision_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            id=w.config_action(root,"upload",{"name":"startup.conf"},SAMPLE)
            w.config_action(root,"select",{"id":id})
            m=w.draft_current(root)
            line=next(r["line"] for r in m["records"] if r["name"]=="HOST")
            new=w.draft_edit(root,id,line,"192.0.2.9")
            idx=w.config_index(root)
            self.assertEqual(idx["draft"],new)
            self.assertEqual(w.config_item(root,idx,id)[1],SAMPLE)
            self.assertEqual(w.config_item(root,idx,new)[1],SAMPLE.replace(b"address-object HOST 192.0.2.2",b"address-object HOST 192.0.2.9"))
            with self.assertRaises(ValueError): w.draft_edit(root,id,line,"192.0.2.8")
            w.config_action(root,"select",{"id":id})
            self.assertEqual(w.draft_current(root)["id"],id)
    def test_value_validation(self):
        for value in ("192.0.2.1","192.0.2.0/24","192.0.2.1-192.0.2.20","fqdn example.org"):
            self.assertEqual(w.draft_value("address",value),value)
        for value in ("192.0.2.300","192.0.2.1/24","192.0.2.20-192.0.2.1","interface-ip lab","192.0.2.1\nshutdown","fqdn a;shutdown"):
            with self.assertRaises(ValueError):w.draft_value("address",value)
        for value in ("tcp eq 443","udp range 53 55","protocol 51"):
            self.assertEqual(w.draft_value("service",value),value)
        for value in ("tcp eq 65536","udp range 55 53","icmp echo","tcp eq 22\nshutdown"):
            with self.assertRaises(ValueError):w.draft_value("service",value)
    def test_uneditable_and_duplicate(self):
        raw=SAMPLE.replace(b"address-object HOST 192.0.2.2",b"address-object HOST 192.0.2.2\r\naddress-object HOST 192.0.2.3")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);id=w.config_action(root,"upload",{"name":"startup.conf"},raw)
            w.config_action(root,"select",{"id":id})
            m=w.draft_current(root)
            for name in ("HOST","LINK","PING"):
                line=next(r["line"] for r in m["records"] if r["name"]==name)
                with self.assertRaises(ValueError): w.draft_edit(root,id,line,"192.0.2.4")
    def test_panel(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w,"config_store",return_value=Path(tmp)):
            root=Path(tmp)
            self.assertIn("No draft selected",w.draft_panel(("address",),"csrf"))
            id=w.config_action(root,"upload",{"name":"startup.conf"},SAMPLE)
            w.config_action(root,"select",{"id":id})
            page=w.draft_panel(("address",),"csrf")
            self.assertIn("DRAFT ONLY",page);self.assertIn("Save revision",page)
            self.assertNotIn("FAKE_SECRET",page)
            self.assertIn("Export current draft",page)
    def test_unicode_line_number(self):
        raw=SAMPLE.replace(b"address-object HOST",b"unknown-note alpha\xe2\x80\xa8beta\r\naddress-object HOST",1)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);id=w.config_action(root,"upload",{"name":"startup.conf"},raw)
            w.config_action(root,"select",{"id":id})
            line=next(r["line"] for r in w.draft_current(root)["records"] if r["name"]=="HOST")
            new=w.draft_edit(root,id,line,"192.0.2.10")
            self.assertEqual(w.config_item(root,w.config_index(root),new)[1],raw.replace(b"address-object HOST 192.0.2.2",b"address-object HOST 192.0.2.10"))

    def test_ui_routes(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location("draft_ui",Path(__file__).resolve().parents[1]/"profiles/bastion-f200/web.py")
        ui=importlib.util.module_from_spec(spec);spec.loader.exec_module(ui)
        from urllib.parse import urlencode
        for g,p,t in w.DRAFT_PAGES:
            path="/ui?"+urlencode({"section":"Configuration","group":g,"page":p,"tab":t})
            self.assertEqual(ui.route(path),("Configuration",g,p,t))
            content=ui.render(path,"0.1.14-dev","lab","192.0.2.1","eth0","1h",{"interfaces":[],"routes":[]})
            self.assertIn("<!--CARDINAL_DRAFT-->",content,(g,p,t))
