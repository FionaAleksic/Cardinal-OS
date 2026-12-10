import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from management import cardinal_update as u
from management import cardinal_management as web

class UpdateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.openssl=shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
        cls.private=cls.root/"test-private.pem"
        cls.key=cls.root/"test-public.pem"
        subprocess.run([cls.openssl,"genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:2048","-out",str(cls.private)],check=True,capture_output=True)
        subprocess.run([cls.openssl,"pkey","-in",str(cls.private),"-pubout","-out",str(cls.key)],check=True,capture_output=True)
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def package(self,base="0.1.12-dev",target="0.1.13-dev",profile=u.PROFILE,tamper=False,extra=False):
        data={n:(b"print('updated')\n" if n.endswith(".py") else b"{}\n" if n.endswith(".json") else b"body{}\n") for n in u.FILES}
        data["VERSION"]=(target+"\n").encode()
        raw=u.canonical({"schema":1,"profile":profile,"scope":"application","base":base,"version":target,"files":{n:u.sha(b) for n,b in data.items()}})
        manifest=self.root/"manifest"; sig=self.root/"sig"
        manifest.write_bytes(raw)
        subprocess.run([self.openssl,"dgst","-sha256","-sign",str(self.private),"-out",str(sig),str(manifest)],check=True,capture_output=True)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("manifest.json",raw);z.writestr("manifest.sig",sig.read_bytes())
            for n,b in data.items():z.writestr(n,b+b"x" if tamper and n=="VERSION" else b)
            if extra:z.writestr("../etc/shadow",b"bad")
        return buf.getvalue()
    def verify(self,raw,current="0.1.12-dev"):
        return u.inspect_package(raw,current,self.key,self.openssl)
    def test_signed_package(self):
        m,d=self.verify(self.package())
        self.assertEqual(m["version"],"0.1.13-dev")
        self.assertEqual(set(d),set(u.FILES))
    def test_tampering(self):
        with self.assertRaises(ValueError): self.verify(self.package(tamper=True))
    def test_path_traversal(self):
        with self.assertRaises(ValueError): self.verify(self.package(extra=True))
    def test_wrong_profile_and_base(self):
        for raw in (self.package(profile="other"),self.package(base="0.1.10-dev"),self.package(target="0.1.12-dev")):
            with self.assertRaises(ValueError): self.verify(raw)
    def test_untrusted_signature(self):
        raw=self.package()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,"w") as out:
                for n in z.namelist():out.writestr(n,b"invalid" if n=="manifest.sig" else z.read(n))
        with self.assertRaises(subprocess.CalledProcessError): self.verify(buf.getvalue())
    def test_apply_and_rollback_preserve_config(self):
        raw=self.package()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); store=root/"store"
            for dests in u.FILES.values():
                for dst in dests:
                    p=root/dst;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"old")
            (root/"etc/cardinal/version").write_text("0.1.12-dev\n")
            (root/"etc/cardinal/profile").write_text(u.PROFILE)
            secret=root/"etc/cardinal/management-interface";secret.write_text("unchanged")
            real=u.inspect_package
            with patch.object(u,"ROOT",root),patch.object(u,"STORE",store),patch.object(u,"restart"),patch.object(u,"inspect_package",side_effect=lambda r,c:real(r,c,self.key,self.openssl)):
                u.apply(raw)
                self.assertEqual(u.installed(),"0.1.13-dev")
                self.assertEqual(secret.read_text(),"unchanged")
                u.rollback()
                self.assertEqual(u.installed(),"0.1.12-dev")
                self.assertEqual(secret.read_text(),"unchanged")
    def test_recover_after_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=root/"store"
            for dests in u.FILES.values():
                for dst in dests:
                    p=root/dst;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"original")
            with patch.object(u,"ROOT",root),patch.object(u,"STORE",store):
                u.make_backup()
                u.atomic(store/"pending",b"pending",0o600)
                (root/"etc/cardinal/version").write_bytes(b"partial")
                u.recover(False)
                self.assertEqual((root/"etc/cardinal/version").read_bytes(),b"original")
                self.assertFalse((store/"pending").exists())
    def test_panel(self):
        with patch.object(web.Path,"read_text",return_value='{"state":"available","target":"0.1.13-dev","message":"<script>"}'):
            page=web.update_panel("0.1.12-dev","csrf-token")
            self.assertIn("Install Verified Update",page)
            self.assertIn("csrf-token",page)
            self.assertNotIn("<script>",page)
