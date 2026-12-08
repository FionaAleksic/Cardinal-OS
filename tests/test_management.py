import unittest
from unittest.mock import patch
from management import cardinal_management as web
from management.cardinal_status_banner import status
import ipaddress
import json
from pathlib import Path

class ManagementTest(unittest.TestCase):
    def test_address_filter(self):
        raw=[{"ifname":"eth1","flags":["UP"],"link_type":"ether","addr_info":[
            {"family":"inet","scope":"global","local":"192.168.10.2","prefixlen":24},
            {"family":"inet","scope":"link","local":"169.254.0.2","prefixlen":16}]}]
        with patch.object(web.subprocess,"check_output",return_value=json.dumps(raw)):
            self.assertEqual(web.addresses("eth1"),[ipaddress.IPv4Interface("192.168.10.2/24")])
            self.assertEqual(web.addresses("eth0"),[])
            self.assertEqual(web.addresses(None),[])
    def test_no_default(self):
        with patch.object(Path,"read_text",side_effect=FileNotFoundError):
            self.assertIsNone(web.selected_interface())
    def test_mac_changed(self):
        with patch.object(Path,"read_text",side_effect=[json.dumps({"interface":"eth1","mac":"00:11:22:33:44:55"}),"00:11:22:33:44:66"]):
            with self.assertRaises(ValueError):
                web.selected_interface()
    def test_valid_selection(self):
        with patch.object(Path,"read_text",side_effect=[json.dumps({"interface":"eth1","mac":"00:11:22:33:44:55"}),"00:11:22:33:44:55"]):
            self.assertEqual(web.selected_interface(),"eth1")
    def test_html_escaped(self):
        html=web.page("0.1.6-dev","<script>","192.168.1.2","eth1","1h")
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertIn("Read-only",html)
    def test_banner_fresh_only(self):
        s={"reason":"listening","interface":"eth1","ip":"192.168.1.2","port":8443,"updated":100}
        self.assertIn("https://192.168.1.2:8443",status(s,104))
        self.assertNotIn("https://",status(s,120))
    def test_banner_disabled(self):
        self.assertIn("disabled",status({"reason":"select-management-interface"},100))
    def test_bind_fail_closed(self):
        with patch.object(web.socket,"SO_BINDTODEVICE",25,create=True), patch.object(web.socket.socket,"setsockopt",side_effect=OSError("denied")):
            with self.assertRaises(OSError):
                web.BoundServer("eth1",ipaddress.IPv4Interface("192.168.1.2/24"))

    def test_iproute2_preserves_link_metadata(self):
        # Real iproute2 -j -4 output omits link_type; full output includes it.
        full=[{"ifname":"eth0","flags":["UP","LOWER_UP"],"link_type":"ether",
               "addr_info":[{"family":"inet","scope":"global","local":"10.1.1.15","prefixlen":8},
                            {"family":"inet6","scope":"global","local":"2001:db8::1","prefixlen":64}]}]
        def ip_output(cmd, **kwargs):
            self.assertEqual(cmd,["ip","-j","address","show","dev","eth0"])
            return json.dumps(full)
        with patch.object(web.subprocess,"check_output",side_effect=ip_output):
            self.assertEqual(web.addresses("eth0"),[ipaddress.IPv4Interface("10.1.1.15/8")])

    def test_non_ethernet_rejected(self):
        raw=[{"ifname":"tun0","flags":["UP"],"link_type":"none",
              "addr_info":[{"family":"inet","scope":"global","local":"10.1.1.15","prefixlen":8}]}]
        with patch.object(web.subprocess,"check_output",return_value=json.dumps(raw)):
            self.assertEqual(web.addresses("tun0"),[])
