import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import ExitStack
from unittest.mock import patch
import zipfile
from management import cardinal_update as u

UNIT=(Path(__file__).resolve().parents[1]/u.UNIT_SOURCE).read_bytes()
OPTIONAL=next(iter(u.OPTIONAL_FILES))

class SystemCUPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys=tempfile.TemporaryDirectory()
        cls.openssl=shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
        cls.private=Path(cls.keys.name)/"private.pem";cls.public=Path(cls.keys.name)/"public.pem"
        subprocess.run([cls.openssl,"genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:2048","-out",str(cls.private)],check=True,capture_output=True)
        subprocess.run([cls.openssl,"pkey","-in",str(cls.private),"-pubout","-out",str(cls.public)],check=True,capture_output=True)
    @classmethod
    def tearDownClass(cls):cls.keys.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.store=self.root/"store"
        for paths in {**u.FILES,**u.SYSTEM_FILES}.values():
            for dst in paths:
                p=self.root/dst;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"old")
                p.chmod(u.file_mode(dst))
        (self.root/"etc/cardinal/version").write_text("0.1.19-dev\n")
        (self.root/"etc/cardinal/profile").write_text(u.PROFILE)
        self.secret=self.root/"etc/cardinal/management-interface";self.secret.write_text("unchanged")
        self.network=self.root/"var/lib/cardinal-interface/desired.json";self.network.parent.mkdir(parents=True);self.network.write_text("saved")
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        real=u.inspect_package
        for key,value in {"ROOT":self.root,"STORE":self.store,"GATE":self.root/"run/gate"}.items():self.stack.enter_context(patch.object(u,key,value))
        self.stack.enter_context(patch.object(u,"inspect_package",side_effect=lambda raw,current:real(raw,current,self.public,self.openssl)))
        self.events=[]
        for method in ("gate","stop_network","start_network","restart","network_health","systemctl"):
            self.stack.enter_context(patch.object(u,method,side_effect=lambda *a,m=method:self.events.append(m)))
    def package(self,base="0.1.19-dev",target="0.1.20-dev",unit=UNIT,extra=False,omit=False,tamper=False):
        mapping={**u.FILES,**u.SYSTEM_FILES,OPTIONAL:u.OPTIONAL_FILES[OPTIONAL]}
        data={n:b"pass\n" if n.endswith(".py") else b"{}\n" if n.endswith(".json") else b"updated\n" for n in mapping}
        data[u.UNIT_SOURCE]=unit
        data["VERSION"]=(target+"\n").encode()
        if omit:del data[u.UNIT_SOURCE]
        if extra:data["etc/shadow"]=b"bad"
        manifest=u.canonical({"schema":2,"profile":u.PROFILE,"scope":"system","base":base,"version":target,"files":{n:u.sha(b) for n,b in data.items()}})
        m=self.root/"manifest";sig=self.root/"sig";m.write_bytes(manifest)
        subprocess.run([self.openssl,"dgst","-sha256","-sign",str(self.private),"-out",str(sig),str(m)],check=True,capture_output=True)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("manifest.json",manifest);z.writestr("manifest.sig",sig.read_bytes())
            for n,b in data.items():z.writestr(n,b+b"x" if tamper and n==OPTIONAL else b)
        return buf.getvalue()
    def test_apply_and_rollback(self):
        u.apply(self.package())
        self.assertEqual(u.installed(),"0.1.20-dev")
        self.assertEqual(self.events,["gate","stop_network","start_network","restart","network_health"])
        added=self.root/u.OPTIONAL_FILES[OPTIONAL][0]
        self.assertTrue(added.exists())
        self.assertEqual(self.network.read_text(),"saved")
        self.assertEqual(self.secret.read_text(),"unchanged")
        u.rollback()
        self.assertFalse(added.exists())
        self.assertEqual(u.installed(),"0.1.19-dev")
        self.assertEqual(self.network.read_text(),"saved")
    def test_unhealthy_new_service_restored(self):
        u.start_network.side_effect=[RuntimeError("new service failed"),None]
        with self.assertRaises(RuntimeError):u.apply(self.package())
        self.assertEqual(u.installed(),"0.1.19-dev")
        self.assertFalse((self.root/u.OPTIONAL_FILES[OPTIONAL][0]).exists())
        self.assertFalse((self.store/"pending").exists())
    def test_boot_recovery(self):
        u.make_backup({**u.FILES,**u.SYSTEM_FILES,OPTIONAL:u.OPTIONAL_FILES[OPTIONAL]},"system","0.1.19-dev")
        u.atomic(self.store/"pending",b"pending",0o600)
        u.atomic(self.root/u.OPTIONAL_FILES[OPTIONAL][0],b"new",0o644)
        (self.root/"etc/cardinal/version").write_text("0.1.20-dev")
        u.recover(False)
        self.assertFalse((self.root/u.OPTIONAL_FILES[OPTIONAL][0]).exists())
        self.assertEqual(u.installed(),"0.1.19-dev")
        self.assertEqual(self.events,["systemctl"])
    def test_signature_and_catalog(self):
        for args in ({"tamper":True},{"extra":True},{"omit":True},{"base":"0.1.18-dev"},{"unit":UNIT+b"\n[Service]\nExecStartPre=/bin/sh\n"}):
            with self.assertRaises(ValueError):u.inspect_package(self.package(**args),"0.1.19-dev")
    def test_gate_failure_no_mutation(self):
        u.gate.side_effect=ValueError("pending trial")
        with self.assertRaises(ValueError):u.apply(self.package())
        self.assertEqual(u.installed(),"0.1.19-dev")
        self.assertFalse((self.store/"pending").exists())
    def test_unit_validation(self):
        u.validate_unit(UNIT)
        for raw in (UNIT.replace(b"/usr/local/bin/cardinal-interface",b"/bin/sh"),UNIT.replace(b"StateDirectoryMode=0700",b"StateDirectoryMode=0777"),UNIT+b"\n[Service]\nRestartSec=5\n"):
            with self.assertRaises(ValueError):u.validate_unit(raw)
    def test_network_health(self):
        c={"name":"eth1","mac":"02:00:00:00:00:01","address":"192.0.2.1/24","mtu":1500}
        n={"pending":None,"saved":[c],"committed":[c],"inventory":[{"name":"eth0","protected":True,"up":True,"addresses":["10.0.0.1/24"]},{**c,"up":True,"protected":False,"addresses":[c["address"]]}]}
        d={"pools":[{"name":"eth1"}],"active":["eth1"],"running":True}
        # Use the actual function instead of the transaction mock.
        self.stack.close()
        with patch.object(u,"fresh",side_effect=[n,d]):self.assertTrue(u.network_health())
        with patch.object(u,"fresh",side_effect=[{**n,"pending":{"trial":1}},d]):
            with self.assertRaises(ValueError):u.network_health()
        with patch.object(u,"fresh",side_effect=[n,{**d,"running":False}]):
            with self.assertRaises(ValueError):u.network_health()
