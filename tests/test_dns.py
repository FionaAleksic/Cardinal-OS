import json
import struct
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from networking import cardinal_dns as d,cardinal_interface as i
from management import cardinal_management as w

QUERY=bytes.fromhex("123401000001000000000000")+b"\x04test\x07example\x00\x00\x01\x00\x01"
ANSWER=bytes.fromhex("123481800001000100000000")+QUERY[12:]+bytes.fromhex("c00c000100010000003c0004c0000201")
class DNSTest(unittest.TestCase):
    def test_questions(self):
        self.assertEqual(d.question(QUERY)[:3],(0x1234,(b"test",b"example"),b"\0\1\0\1"))
        self.assertTrue(d.response_ok(QUERY,ANSWER))
        self.assertFalse(d.response_ok(QUERY,b"\x12\x35"+ANSWER[2:]))
        self.assertFalse(d.response_ok(QUERY,ANSWER.replace(b"test",b"xxxx")))
        self.assertTrue(d.response_ok(QUERY,d.failure(QUERY)))
        self.assertEqual(d.failure(QUERY)[3]&15,2)
    def test_invalid_queries(self):
        for raw in (b"short",QUERY[:14],QUERY[:12]+b"\xc0\x0c\x00\x01\x00\x01",ANSWER,QUERY[:4]+b"\x00\x02"+QUERY[6:]):
            with self.assertRaises(ValueError):d.question(raw)
    def test_allowed_servers(self):
        self.assertEqual(d.allowed_servers(["198.51.100.1"],"198.51.100.20/24",set()),["198.51.100.1"])
        for v in ([],["8.8.8.8"],["198.51.100.20"],["198.51.100.255"],["198.51.100.0"],["198.51.100.1"]*2,["127.0.0.1"],["invalid"]):
            with self.assertRaises(ValueError):d.allowed_servers(v,"198.51.100.20/24",set())
        with self.assertRaises(ValueError):d.allowed_servers(["198.51.100.1"],"198.51.100.20/24",{"198.51.100.1"})
    def test_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);identity={"lan":{"name":"eth1","address":"192.0.2.1/24"},"wan":{"name":"eth2","mac":"02:00:00:00:00:02"}}
            cfg={"lan":identity["lan"],"wan":{**identity["wan"],"address":"198.51.100.20/24"},"gateway":"198.51.100.1"}
            engine=SimpleNamespace(root=root,persistent=root,backend=SimpleNamespace(links=lambda:[]))
            u=SimpleNamespace(active=True,saved=identity,candidate=lambda:(cfg,[1,2]))
            dyn=SimpleNamespace(lease={"dns":["198.51.100.1"],"expires":100})
            dns=d.DNS(engine,i.atomic,u,dyn)
            with patch.object(dns,"tick"):
                dns.change({"action":"dns-save","mode":"auto","servers":[]})
            self.assertEqual(dns.candidate()["servers"],["198.51.100.1"])
            self.assertEqual(json.loads(dns.path.read_text())["uplink"],identity)
            dyn.lease["dns"]=["8.8.8.8"]
            with self.assertRaises(ValueError):dns.candidate()
            with patch.object(dns,"tick"):
                dns.change({"action":"dns-save","mode":"static","servers":["198.51.100.2"]})
            self.assertEqual(dns.candidate()["servers"],["198.51.100.2"])
            u.active=False
            with self.assertRaises(ValueError):dns.candidate()
            dns.change({"action":"dns-disable"})
            self.assertIsNone(dns.saved)
    def test_summary(self):
        import time
        state={"updated":time.time(),"dynamic":{"saved":{"name":"eth2"},"lease":{"address":"198.51.100.20/24"}},"uplink":{"active":True},"dns":{"active":True}}
        with patch.object(w.WAN_STATE.__class__,"read_text",return_value=json.dumps(state)):
            html=w.wan_summary();self.assertIn("198.51.100.20/24",html);self.assertIn("DNS listener",html)
