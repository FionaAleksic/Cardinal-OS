import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from management import cardinal_provision as p
from management.cardinal_status_banner import status

class ProvisionTest(unittest.TestCase):
    def test_inventory_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,index,kind in (("eth9",3,1),("eth1",5,1),("lo",1,772)):
                d=root/name; d.mkdir()
                for key,val in (("type",kind),("ifindex",index),("address","00:11:22:33:44:55")):
                    (d/key).write_text(str(val))
            self.assertEqual([x[1] for x in p.inventory(root)],["eth9","eth1"])
    def test_dhcp_default(self):
        self.assertIn("iface eth0 inet dhcp",p.stanza("eth0","dhcp"))
    def test_static(self):
        self.assertIn("192.168.10.2/24",p.stanza("eth0","static","192.168.10.2/24"))
        with self.assertRaises(ValueError):
            p.stanza("eth0","static","192.168.10.0/24")
    def test_decline(self):
        with patch.object(p,"inventory",return_value=[(2,"eth0","00:11:22:33:44:55")]),patch("builtins.input",side_effect=["","","n"]),patch.object(p,"provision") as save:
            self.assertFalse(p.setup())
            save.assert_not_called()
    def test_default_confirmation(self):
        with patch.object(p,"inventory",return_value=[(2,"eth0","00:11:22:33:44:55")]),patch("builtins.input",side_effect=["","","y"]),patch.object(p,"provision") as save:
            self.assertTrue(p.setup())
            save.assert_called_once_with("eth0","00:11:22:33:44:55","dhcp",None)
    def test_no_ip(self):
        self.assertIn("DHCP",status({"reason":"no-ipv4"},0))
    def test_bind_failed(self):
        self.assertIn("bind failed",status({"reason":"bind-failed"},0))


    def test_persist_dhcp_without_overwriting_other_interfaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            main=root/"interfaces"
            original="auto lo\niface lo inet loopback\niface eth9 inet static\n    address 10.1.1.2/24\n"
            main.write_text(original)
            cfg=root/"cardinal"/"selection"
            network=root/"interfaces.d"/"management"
            with patch.object(p,"MAIN",main),patch.object(p,"CONFIG",cfg),patch.object(p,"NETWORK",network),patch.object(p,"configured",return_value=False):
                p.provision("eth0","00:11:22:33:44:55",offline=True)
                self.assertIn("iface eth0 inet dhcp",network.read_text())
                self.assertTrue(main.read_text().startswith(original))
                self.assertIn('"mode": "dhcp"',cfg.read_text())
                with self.assertRaises(ValueError):
                    p.provision("eth1","00:11:22:33:44:66",offline=True)

    def test_existing_installer_config_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            main=root/"interfaces"
            original="iface eth0 inet static\n    address 10.1.1.2/24\n"
            main.write_text(original)
            cfg=root/"cardinal"/"selection"
            network=root/"interfaces.d"/"management"
            with patch.object(p,"MAIN",main),patch.object(p,"CONFIG",cfg),patch.object(p,"NETWORK",network),patch.object(p,"configured",return_value=True):
                p.provision("eth0","00:11:22:33:44:55",offline=True)
                self.assertEqual(main.read_text(),original)
                self.assertFalse(network.exists())
                self.assertIn('"mode": "existing"',cfg.read_text())
