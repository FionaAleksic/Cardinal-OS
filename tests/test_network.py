import json
import unittest
from pathlib import Path
from networking.cardinal_network import render

class NetworkTest(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((Path(__file__).resolve().parents[1] / "networking/example.json").read_text())

    def test_valid(self):
        result = render(self.config)
        self.assertIn("DHCP=ipv4", result["10-cardinal-wan.network"])
        self.assertIn("192.168.1.1/24", result["10-cardinal-lan.network"])
        self.assertIn("policy drop", result["cardinal.nft"])
        self.assertIn("masquerade", result["cardinal.nft"])
        self.assertNotIn("dport 443", result["cardinal.nft"])
        self.assertEqual(json.loads(result["kea-dhcp4.conf"])["Dhcp4"]["interfaces-config"]["interfaces"], ["eth1"])

    def test_reject_invalid(self):
        cases = [
            {"wan":"eth1"}, {"wan":"lo"}, {"wan":"eth0\"\naccept"},
            {"lan_address":"192.168.1.0/24"}, {"lan_address":"127.0.0.1/24"},
            {"dhcp_start":"192.168.1.1"}, {"dhcp_end":"192.168.2.1"},
            {"dhcp_start":"192.168.1.200"}, {"wan_network":"192.168.1.128/25"},
            {"lan_address":"192.168.1.1/31"}, {"lan_address":"::1/64"},
            {"extra":"unsupported"}
        ]
        for change in cases:
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                render(self.config | change)

    def test_missing_field(self):
        del self.config["lan"]
        with self.assertRaises(ValueError):
            render(self.config)

if __name__ == "__main__":
    unittest.main()
