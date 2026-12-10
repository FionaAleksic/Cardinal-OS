import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from management import cardinal_management as w
from test_config_engine import SAMPLE

class ObjectTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.id=w.config_action(self.root,"upload",{"name":"startup.conf"},SAMPLE)
        w.config_action(self.root,"select",{"id":self.id})
    def change(self,op,kind,name,value=""):
        self.id=w.object_change(self.root,self.id,op,kind,name,value)
        return w.draft_current(self.root)
    def test_create_and_remove(self):
        old=self.id
        m=self.change("add","address","NEW","192.0.2.12")
        self.assertIn("NEW",[r["name"] for r in m["records"]])
        self.assertEqual(w.config_item(self.root,w.config_index(self.root),old)[1],SAMPLE)
        m=self.change("remove","address","NEW")
        self.assertNotIn("NEW",[r["name"] for r in m["records"]])
        self.change("add","service","NEW_TCP","tcp eq 8443")
        self.change("remove","service","NEW_TCP")
    def test_group_members_and_cycles(self):
        self.change("add","address-group","G1","HOST")
        self.change("add","address-group","G2","group:G1, NET")
        with self.assertRaises(ValueError):self.change("members","address-group","G1","group:G2")
        with self.assertRaises(ValueError):self.change("members","address-group","G1","MISSING")
        with self.assertRaises(ValueError):self.change("remove","address-group","G1")
        self.change("members","address-group","G2","NET")
        self.change("remove","address-group","G1")
        self.change("add","service-group","G3","HTTPS")
        self.change("members","service-group","G3","DNS")
    def test_zones(self):
        self.change("add","zone","DMZ","vlan10")
        with self.assertRaises(ValueError):self.change("add","zone","OTHER","vlan10")
        with self.assertRaises(ValueError):self.change("members","zone","DMZ","missing")
        self.change("members","zone","DMZ","")
        self.change("remove","zone","DMZ")
    def test_refs_and_duplicate(self):
        for kind,name in (("address","HOST"),("service","HTTPS"),("zone","LAN")):
            with self.assertRaises(ValueError):self.change("remove",kind,name)
        for kind,name,val in (("address","host","192.0.2.1"),("address","any","192.0.2.1"),("address-group","HOST",""),("service","TEST","tcp eq 0")):
            with self.assertRaises(ValueError):self.change("add",kind,name,val)
        with self.assertRaises(ValueError):self.change("add","address","Bad\nname","192.0.2.1")
    def test_opaque_reference_and_block(self):
        raw=SAMPLE+b"address-object FREE 192.0.2.22\r\n!\r\nunknown-vendor-command FREE\r\n!\r\nobject-group address COMPLEX\r\n description keep-this\r\n!\r\n"
        self.id=w.config_action(self.root,"upload",{"name":"other.conf"},raw)
        w.config_action(self.root,"select",{"id":self.id})
        with self.assertRaises(ValueError):self.change("remove","address","FREE")
        with self.assertRaises(ValueError):self.change("members","address-group","COMPLEX","HOST")
    def test_empty_draft(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);id=w.object_new_draft(root)
            self.assertEqual(w.draft_current(root)["id"],id)
            new=w.object_change(root,id,"add","address","FIRST","192.0.2.5")
            self.assertTrue(any(r["name"]=="FIRST" for r in w.draft_current(root)["records"]))
            self.assertNotEqual(new,id)
            with self.assertRaises(ValueError):w.object_new_draft(root)
    def test_panel(self):
        self.change("add","address","FREE","192.0.2.50")
        with patch.object(w,"config_store",return_value=self.root):
            page=w.draft_panel(("address",),"csrf")
            self.assertIn("Add address",page)
            self.assertIn("Reference lines:",page)
            self.assertIn("Remove in new revision",page)
            self.assertNotIn("FAKE_SECRET",page)
            self.assertIn("csrf",page)
    def test_stale(self):
        old=self.id
        self.change("add","address","NEW","192.0.2.11")
        with self.assertRaises(ValueError):w.object_change(self.root,old,"add","address","STALE","192.0.2.12")
