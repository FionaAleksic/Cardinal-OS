import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("release_identity",Path(__file__).resolve().parents[1]/"build/iso-builder/release_identity.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ReleaseIdentityTest(unittest.TestCase):
    def test_foundation(self):
        self.assertEqual(module.identity("foundation","0.1.8-dev"),("v0.1.8-dev","CARDINAL-OS-v0.1.8-dev-amd64.iso"))
    def test_variant(self):
        self.assertEqual(module.identity("bastion-f200","0.1.9-dev"),("bastion-f200-v0.1.9-dev","CARDINAL-OS-BASTION-F200-v0.1.9-dev-amd64.iso"))
    def test_bad_profile(self):
        for p in ("../bad","BASTION F200","foo/bar",""):
            with self.assertRaises(ValueError):
                module.identity(p,"0.1.9-dev")
    def test_bad_version(self):
        with self.assertRaises(ValueError):
            module.identity("foundation","0.1.8-dev.1")
