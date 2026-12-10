import ipaddress
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock
from management import cardinal_ssh as ssh
from management import cardinal_management as web
from management.cardinal_status_banner import ssh_status

class SSHTest(unittest.TestCase):
    def test_selected_address_and_marker(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(web.auth,"ROOT",Path(tmp)), patch.object(web,"selected_interface",return_value="eth0"), patch.object(web,"addresses",return_value=[ipaddress.IPv4Interface("192.0.2.2/24")]):
            root=Path(tmp)
            self.assertIsNone(ssh.target())
            (root/"credentials.json").touch()
            self.assertIsNone(ssh.target())
            (root/"ssh-enabled").touch()
            self.assertEqual(ssh.target(),("eth0",ipaddress.IPv4Interface("192.0.2.2/24")))
    def test_socket_is_bound_to_device_and_address(self):
        sock=MagicMock()
        with patch.object(ssh.socket,"socket",return_value=sock),patch.object(ssh.socket,"SO_BINDTODEVICE",25,create=True):
            self.assertIs(ssh.listen("eth0",ipaddress.IPv4Interface("192.0.2.2/24")),sock)
            sock.setsockopt.assert_any_call(ssh.socket.SOL_SOCKET,25,b"eth0\0")
            sock.bind.assert_called_once_with(("192.0.2.2",22))
    def test_bind_fails_closed(self):
        sock=MagicMock()
        sock.setsockopt.side_effect=OSError("denied")
        with patch.object(ssh.socket,"socket",return_value=sock),patch.object(ssh.socket,"SO_BINDTODEVICE",25,create=True):
            with self.assertRaises(OSError): ssh.listen("eth0",ipaddress.IPv4Interface("192.0.2.2/24"))
            sock.close.assert_called_once()
            sock.listen.assert_not_called()
    def test_subnet(self):
        addr=ipaddress.IPv4Interface("192.0.2.2/24")
        self.assertTrue(ssh.peer_allowed("192.0.2.9",addr))
        self.assertFalse(ssh.peer_allowed("198.51.100.9",addr))
    def test_banner(self):
        state={"ip":"192.0.2.2","updated":100}
        self.assertEqual(ssh_status(state,105),"SSH: ssh root@192.0.2.2")
        self.assertNotIn("192.0.2.2",ssh_status(state,120))
    def test_common_password_via_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"server.key").touch()
            (root/"server.crt").touch()
            grp=types.SimpleNamespace(getgrnam=lambda _:types.SimpleNamespace(gr_gid=123))
            with patch.dict("sys.modules",{"grp":grp}), patch.object(web.auth,"ROOT",root),patch.object(web.auth,"ROUNDS",1000),patch.object(web.os,"chown",create=True),patch.object(web.subprocess,"run") as run:
                self.assertTrue(web.initialize_auth("test-only-long-password"))
                self.assertTrue(web.auth.verify("test-only-long-password",json.loads((root/"credentials.json").read_text())))
                self.assertTrue((root/"ssh-enabled").exists())
                call=run.call_args_list[0]
                self.assertEqual(call.args[0],["chpasswd"])
                self.assertEqual(call.kwargs["input"],"root:test-only-long-password\n")
                with self.assertRaises(ValueError): web.initialize_auth("friend")
                with self.assertRaises(ValueError): web.initialize_auth("long:bad:password")
