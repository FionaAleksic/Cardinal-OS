import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from cli.cardinal_console import make_draft, validate, save, load, discover, wizard

LINKS = [
    {"name": "eth0", "mac": "00:11:22:33:44:55", "state": "UP", "carrier": True, "ipv4": ["10.77.0.2/24"]},
    {"name": "eth1", "mac": "00:11:22:33:44:66", "state": "DOWN", "carrier": False, "ipv4": []},
]

def draft(**changes):
    args = dict(wan="eth0", lan="eth1", address="192.168.1.1/24",
                start="192.168.1.100", end="192.168.1.199", links=LINKS)
    return make_draft(**(args | changes))

class SetupTest(unittest.TestCase):
    def test_valid(self):
        c = draft()
        self.assertEqual(c["mode"], "draft")
        self.assertEqual(c["interfaces"]["wan"], LINKS[0]["mac"])
        self.assertEqual(validate(c, LINKS), c)

    def test_invalid_assignments(self):
        for change in ({"lan":"eth0"}, {"wan":"missing"}, {"start":"192.168.1.1"},
                       {"end":"192.168.2.1"}, {"address":"10.77.0.1/24",
                        "start":"10.77.0.100","end":"10.77.0.199"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                draft(**change)

    def test_changed_hardware(self):
        c = draft()
        with self.assertRaises(ValueError):
            validate(c, LINKS[:1])
        changed = [LINKS[0] | {"mac":"00:00:00:00:00:00"}, LINKS[1]]
        with self.assertRaises(ValueError):
            validate(c, changed)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"config"/"draft.json"
            self.assertIsNone(load(p))
            c = draft()
            save(p,c)
            self.assertEqual(load(p), c)
            if os.name == "posix":
                self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            save(p,c)
            self.assertEqual(list(p.parent.iterdir()),[p])

    def test_discovery(self):
        raw = [{"ifname":"lo","link_type":"loopback"},
               {"ifname":"eth0","link_type":"ether","address":"AA:BB:CC:DD:EE:FF",
                "flags":["UP","LOWER_UP"],"operstate":"UP",
                "addr_info":[{"family":"inet","local":"10.0.0.2","prefixlen":24}]}]
        with patch("cli.cardinal_console.ip_json",return_value=raw):
            result = discover()
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["ipv4"],["10.0.0.2/24"])
        self.assertEqual(result[0]["mac"],"aa:bb:cc:dd:ee:ff")

    def test_wizard_cancel_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"draft.json"
            with patch("cli.cardinal_console.discover",return_value=LINKS), patch("builtins.input",side_effect=["1","2","","","","no"]):
                wizard(p)
            self.assertFalse(p.exists())

    def test_wizard_confirm_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"draft.json"
            with patch("cli.cardinal_console.discover",return_value=LINKS), patch("builtins.input",side_effect=["1","2","","","","yes"]):
                wizard(p)
            self.assertEqual(load(p),draft())

    def test_single_nic(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"draft.json"
            with patch("cli.cardinal_console.discover",return_value=LINKS[:1]), patch("builtins.input") as prompt:
                wizard(p)
            prompt.assert_not_called()
            self.assertFalse(p.exists())

if __name__ == "__main__":
    unittest.main()
