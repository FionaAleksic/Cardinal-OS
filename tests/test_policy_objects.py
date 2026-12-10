import json
import time
import unittest
from unittest.mock import patch
from networking import cardinal_firewall as f
from management import cardinal_management as w
import test_zones

class PolicyObjectTest(unittest.TestCase):
    def setUp(self):
        fixture=test_zones.ZoneTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f=fixture.f
        self.o=self.f.objects
        self.req={"action":"object-rule-add","source":"eth1","destination":"eth3","src":"Office","dst":"any","service":"Web","verdict":"allow","log":False}
    def save(self,name,kind,value):
        self.f.change_object({"action":"object-save","name":name,"kind":kind,"value":value})
    def remove(self,name):
        self.f.change_object({"action":"object-remove","name":name})
    def seed(self):
        self.save("Office","subnet","192.0.2.0/24")
        self.save("Web","tcp","443")
    def test_persistence(self):
        self.seed()
        self.save("Office","host","192.0.2.1")
        self.assertEqual(f.PolicyObjects(self.o.path,self.o.atomic).resolve("Office"),["192.0.2.1/32"])
        self.remove("Office")
        self.assertNotIn("Office",self.o.saved)
    def test_range(self):
        self.save("Range","range","192.0.2.2-192.0.2.5")
        self.assertEqual(self.o.resolve("Range"),["192.0.2.2/31","192.0.2.4/31"])
    def test_groups_and_references(self):
        self.seed()
        self.save("Client","host","198.51.100.2")
        self.save("DNS","udp","53")
        self.save("Sites","address-group","Office,Client")
        self.save("Services","service-group","Web,DNS")
        self.f.append_object_rules({**self.req,"src":"Sites","service":"Services"})
        self.assertEqual(len(self.f.saved["rules"]),4)
        self.assertIn("udp dport 53",f.compile_rules(self.f.saved["rules"]))
        for name in ("Sites","Services","Client","Web"):
            with self.assertRaises(ValueError):self.remove(name)
        with self.assertRaises(ValueError):self.save("Sites","host","192.0.2.5")
        self.f.saved["rules"]=[]
        self.remove("Sites");self.remove("Client")
    def test_bad_values(self):
        for kind,value in (("host","::1"),("range","192.0.2.9-192.0.2.1"),("subnet","192.0.2.1/24"),("tcp","65536"),("udp","9-1"),("tcp","1;drop"),("service-group","Missing")):
            with self.assertRaises(ValueError):self.save("Bad",kind,value)
        self.seed()
        with self.assertRaises(ValueError):self.save("office","host","192.0.2.1")
        with self.assertRaises(ValueError):self.save("any","host","192.0.2.1")
        with self.assertRaises(ValueError):self.save("Wrong","address-group","Web")
        self.save("Group","address-group","Office")
        with self.assertRaises(ValueError):self.save("Nested","address-group","Group")
    def test_expansion_limit(self):
        self.seed()
        for _ in range(32):self.f.append_object_rules(self.req)
        before=self.f.path.read_bytes()
        with self.assertRaises(ValueError):self.f.append_object_rules(self.req)
        self.assertEqual(self.f.path.read_bytes(),before)
    def test_reference_validation_and_disabled_gate(self):
        self.seed();self.f.append_object_rules(self.req)
        self.f.validate(self.f.saved)
        bad=json.loads(json.dumps(self.f.saved));bad["rules"][0]["port"]="444"
        with self.assertRaises(ValueError):self.f.validate(bad)
        self.f.saved["enabled"]=True
        with self.assertRaises(ValueError):self.remove("Web")
        with self.assertRaises(ValueError):self.f.append_object_rules(self.req)
    def test_ui(self):
        self.seed()
        status={"updated":time.time(),**self.f.status()}
        with patch.object(w.FIREWALL_STATE.__class__,"read_text",return_value=json.dumps(status)),patch.object(w,"network_state",return_value={"pending":None,"committed":[{"name":"eth1"},{"name":"eth3"}]}):
            self.assertIn("Office",w.policy_object_panel("token","Address"))
            self.assertIn("Web",w.policy_object_panel("token","Service"))
            self.assertIn("Append object rules",w.policy_object_panel("token","Policy"))
