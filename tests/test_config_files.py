import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from email import policy
from email.parser import BytesParser
from management import cardinal_management as w

SAMPLE=(b"! saved at 2026-01-01 00:00:00\r\n"
        b"! model: USG FLEX 200\r\n! firmware version: 5.39(ABUI.1)\r\n!\r\n"
        b"interface lab\r\n ip address 192.0.2.1 255.255.255.0\r\n!\r\n"
        b"ip dhcp pool LAB\r\n network 192.0.2.0 255.255.255.0\r\n!\r\n"
        b"address-object TEST 192.0.2.2\r\nservice-object TEST tcp eq 443\r\n!\r\n"
        b"secure-policy 1\r\n action deny\r\n!\r\n"
        b"secure-policy default-rule action deny log\r\n!\r\n"
        b"unknown-vendor-command preserve-this\r\n!\r\n")
class ConfigFileTest(unittest.TestCase):
    def test_analysis(self):
        r=w.inspect_config(SAMPLE)
        self.assertEqual(r["firmware"],"5.39(ABUI.1)")
        self.assertEqual(r["counts"]["Interfaces"],1)
        self.assertEqual(r["counts"]["IPv4 firewall rules"],1)
        self.assertEqual(r["counts"]["Services"],1)
        self.assertEqual(r["state"],"draft-only")
    def test_invalid_header_and_binary(self):
        for raw in (b"",b"random",SAMPLE.replace(b"USG FLEX 200",b"other"),SAMPLE+b"\x00",b"x"*(w.CONFIG_MAX+1)):
            with self.assertRaises((ValueError,UnicodeError)): w.inspect_config(raw)
    def test_roundtrip_backup_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            id=w.config_action(root,"upload",{"name":"startup-config.conf"},SAMPLE)
            w.config_action(root,"select",{"id":id})
            backup=w.config_action(root,"backup",{"id":id})
            index=w.config_index(root)
            self.assertEqual(index["draft"],id)
            self.assertEqual(w.config_item(root,index,id)[1],SAMPLE)
            self.assertEqual(w.config_item(root,index,backup)[1],SAMPLE)
            with self.assertRaises(ValueError): w.config_action(root,"delete",{"id":id})
            w.config_action(root,"select",{"id":backup})
            w.config_action(root,"delete",{"id":id})
            self.assertEqual(w.config_index(root)["draft"],backup)
            self.assertFalse((root/(id+".conf")).exists())
    def test_filename_traversal_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ("../startup.conf","bad\r\n.conf","startup.sh"):
                with self.assertRaises(ValueError): w.config_action(root,"upload",{"name":name},SAMPLE)
            id=w.config_action(root,"upload",{"name":"startup.conf"},SAMPLE)
            (root/(id+".conf")).write_bytes(SAMPLE+b"modified")
            with self.assertRaises(ValueError): w.config_item(root,w.config_index(root),id)
            with self.assertRaises(ValueError): w.config_action(root,"delete",{"id":"../../etc/shadow"})
    def test_multipart_preserves_bytes(self):
        body=(b"--BOUND\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\ncsrf\r\n"
              b"--BOUND\r\nContent-Disposition: form-data; name=\"package\"; filename=\"startup.conf\"\r\n"
              b"Content-Type: application/octet-stream\r\n\r\n"+SAMPLE+b"\r\n--BOUND--\r\n")
        m=BytesParser(policy=policy.default).parsebytes(b"Content-Type: multipart/form-data; boundary=BOUND\r\nMIME-Version: 1.0\r\n\r\n"+body)
        self.assertEqual(list(m.iter_parts())[1].get_payload(decode=True),SAMPLE)
    def test_preview_escapes(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w,"config_store",return_value=Path(tmp)):
            raw=SAMPLE.replace(b"5.39(ABUI.1)",b"<script>")
            id=w.config_action(Path(tmp),"upload",{"name":"startup.conf"},raw)
            w.config_action(Path(tmp),"select",{"id":id})
            page=w.config_panel("secret-token")
            self.assertIn("secret-token",page)
            self.assertIn("Selected draft",page)
            self.assertNotIn("<script>",page)
            self.assertNotIn("192.0.2.1",page)
