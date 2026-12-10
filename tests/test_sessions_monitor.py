import http.client
import io
import ipaddress
import json
from pathlib import Path
import struct
import unittest
from http.server import HTTPServer
from threading import Thread
from unittest.mock import patch, Mock

from management import cardinal_auth as auth
from management import cardinal_management as web
from networking import cardinal_sessions as s

LAN = {"name":"eth1", "mac":"00:00:00:00:00:01", "role":"LAN", "address":"192.0.2.1/24"}
DMZ = {"name":"eth2", "mac":"00:00:00:00:00:02", "role":"DMZ", "address":"198.51.100.1/24"}
WAN = {"name":"eth3", "mac":"00:00:00:00:00:03", "role":"WAN", "address":"203.0.113.1/24"}
CFG = {p["name"]:p for p in (LAN,DMZ,WAN)}
INV = [{"name":"eth0","mac":"00:00:00:00:00:00","addresses":["172.16.0.1/24"],"up":True,"protected":True}]
INV += [{"name":p["name"],"mac":p["mac"],"addresses":[p["address"]],"up":True,"protected":False} for p in CFG.values()]
OUTBOUND = b"ipv4 2 tcp 6 300 ESTABLISHED src=192.0.2.8 dst=203.0.113.9 sport=41233 dport=443 packets=4 bytes=192 src=203.0.113.9 dst=203.0.113.1 sport=443 dport=41233 packets=2 bytes=128 [ASSURED] mark=123 use=1\n"
DNAT = b"ipv4 2 udp 17 20 src=203.0.113.9 dst=203.0.113.1 sport=23129 dport=9000 [UNREPLIED] src=198.51.100.8 dst=203.0.113.9 sport=8080 dport=23129 mark=0 use=1\n"
LOCAL = b"ipv4 2 tcp 6 300 ESTABLISHED src=192.0.2.8 dst=192.0.2.1 sport=41233 dport=8443 src=192.0.2.1 dst=192.0.2.8 sport=8443 dport=41233 [ASSURED] mark=0 use=1\n"


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.scope=s.scope_for(CFG,INV)

    def test_snat_dnat_redaction(self):
        rows, overflow=s.parse_dump(OUTBOUND+DNAT,self.scope)
        self.assertFalse(overflow)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["protocol"],"tcp")
        self.assertEqual(rows[0]["timeout_seconds"],300)
        self.assertEqual(rows[0]["original"]["source"],{"address":"192.0.2.8","port":41233})
        self.assertIsNone(rows[0]["original"]["destination"])
        self.assertEqual(rows[0]["reply"],{"source":None,"destination":None})
        self.assertEqual(rows[1]["reply"]["source"],{"address":"198.51.100.8","port":8080})
        self.assertEqual(rows[1]["state"],"UNREPLIED")
        private=json.dumps(rows)
        for hidden in ("203.0.113.", "mark", "packets", "bytes"):
            self.assertNotIn(hidden,private)
        self.assertEqual(s.validate_snapshot(s.snapshot("ok",rows,sampled_at=100))["rows"],rows)

    def test_local_management_and_unmanaged_flows_excluded(self):
        protected=OUTBOUND.replace(b"203.0.113.9",b"172.16.0.8")
        unmanaged=OUTBOUND.replace(b"192.0.2.8",b"10.0.0.8")
        appliance_outbound=OUTBOUND.replace(b"192.0.2.8",b"192.0.2.1")
        non_unicast=DNAT.replace(b"203.0.113.1",b"224.0.0.1")
        ipv6=b"ipv6 10 tcp 6 20 ESTABLISHED src=::1 dst=::1 sport=80 dport=12345\n"
        rows,_=s.parse_dump(LOCAL+protected+unmanaged+appliance_outbound+non_unicast+ipv6,self.scope)
        self.assertEqual(rows,[])

    def test_invalid_supported_records_fail_closed_and_output_is_bounded(self):
        malformed=OUTBOUND.replace(b"sport=41233",b"sport=99999",1)
        for invalid in (malformed,b"unexpected backend message\n",b"ipv4 2 tcp 6 300\n"):
            with self.assertRaises(ValueError):
                s.parse_dump(invalid,self.scope)
        rows,overflow=s.parse_dump(OUTBOUND*(s.MAX_ROWS+1),self.scope)
        self.assertTrue(overflow)
        self.assertEqual(len(rows),s.MAX_ROWS)

    def test_scope_demands_live_confirmed_nonmanagement_identity(self):
        mismatched=[{**entry,"up":False} if entry["name"]=="eth1" else entry for entry in INV]
        not_confirmed={k:v for k,v in CFG.items() if k!="eth2"}
        self.assertEqual(s.scope_for(not_confirmed,mismatched)[0],set())
        with self.assertRaises(ValueError):
            s.scope_for(CFG,INV[1:])


class MonitorTest(unittest.TestCase):
    def test_process_has_fixed_argv_byte_cap_and_timeout(self):
        proc=Mock()
        proc.__enter__=Mock(return_value=proc)
        proc.__exit__=Mock(return_value=False)
        proc.poll.return_value=None
        proc.stdout.fileno.return_value=3
        selector=Mock()
        selector.__enter__=Mock(return_value=selector)
        selector.__exit__=Mock(return_value=False)
        selector.select.return_value=[True]
        with patch.object(s,"MAX_CAPTURE",16), patch.object(s.subprocess,"Popen",return_value=proc) as start, patch.object(s.selectors,"DefaultSelector",return_value=selector), patch.object(s.os,"read",return_value=b"row\npartial-line-") as read:
            self.assertEqual(s.dump(),(b"row",True))
            read.assert_called_once_with(3,17)
            self.assertEqual(start.call_args.args[0],s.COMMAND)
            self.assertEqual(start.call_args.kwargs["stderr"],s.subprocess.DEVNULL)
            proc.kill.assert_called_once()
            proc.kill.reset_mock()
            selector.select.return_value=[]
            with self.assertRaises(TimeoutError):s.dump()
            self.assertGreater(selector.select.call_args.args[0],0)
            self.assertLessEqual(selector.select.call_args.args[0],s.COMMAND_TIMEOUT)
            proc.kill.assert_called_once()

    def test_action_and_monitor_refresh(self):
        self.assertEqual(s.COMMAND,("/usr/sbin/conntrack","-L","-f","ipv4","-o","extended"))
        now=[1]
        dump=Mock(return_value=(OUTBOUND,True))
        monitor=s.SessionMonitor(read=dump,clock=lambda:now[0],wall=lambda:103)
        req={"action":s.ACTION}
        self.assertEqual(monitor.reply({**req,"family":"ipv6"},True,CFG,INV),{"ok":False})
        self.assertEqual(monitor.reply(req,False,CFG,INV)["snapshot"]["state"],"disabled")
        dump.assert_not_called()
        result=monitor.reply(req,True,CFG,INV)["snapshot"]
        self.assertEqual(result["sampled_at"],103)
        self.assertTrue(result["truncated"])
        self.assertEqual(result,monitor.reply(req,True,CFG,INV)["snapshot"])
        self.assertEqual(dump.call_count,1)
        now[0]+=s.CACHE_SECONDS
        dump.side_effect=TimeoutError("Private raw diagnostic")
        result=monitor.reply(req,True,CFG,INV)["snapshot"]
        self.assertEqual(result,s.snapshot("unavailable"))
        self.assertNotIn("Private",json.dumps(result))
        self.assertEqual(dump.call_count,2)

    def test_cache_invalidated_by_scope_and_maintenance(self):
        dump=Mock(return_value=(OUTBOUND+DNAT,False))
        monitor=s.SessionMonitor(read=dump)
        req={"action":s.ACTION}
        self.assertEqual(len(monitor.reply(req,True,CFG,INV)["snapshot"]["rows"]),2)
        limited={DMZ["name"]:DMZ}
        self.assertEqual(len(monitor.reply(req,True,limited,INV)["snapshot"]["rows"]),1)
        self.assertEqual(dump.call_count,2)
        self.assertEqual(monitor.reply(req,True,CFG,INV,maintenance=True)["snapshot"],s.snapshot("unavailable"))
        self.assertEqual(dump.call_count,2)

    def test_egress_rejects_unexpected_or_bad_shape(self):
        data=s.snapshot("ok",sampled_at=1)
        for extra in ({**data,"stderr":"private"}, {**data,"schema":True},
                      {**data,"rows":[{"raw":"test"}]}, {**data,"rows":[{}]*(s.MAX_ROWS+1)},
                      {**data,"state":"disabled","truncated":True}):
            with self.assertRaises(ValueError):
                s.validate_snapshot(extra)

    def test_socket_request_is_fixed_and_reply_is_bounded(self):
        record=s.snapshot("ok",sampled_at=100)
        sock=Mock()
        sock.__enter__=Mock(return_value=sock)
        sock.__exit__=Mock(return_value=False)
        def response(raw):
            class Limited(io.BytesIO):
                def readline(self,size=-1):
                    if size!=s.MAX_REPLY+1:
                        raise AssertionError("Session read size was not bounded")
                    return super().readline(size)
            return Limited(raw)
        sock.makefile.return_value=response(json.dumps({"ok":True,"snapshot":record}).encode()+b"\n")
        with patch.object(web.socket,"AF_UNIX",1,create=True), patch.object(web.socket,"socket",return_value=sock):
            self.assertEqual(web.session_snapshot(),record)
            sent=sock.sendall.call_args.args[0]
            self.assertEqual(struct.unpack("!I",sent[:4])[0],len(sent)-4)
            self.assertEqual(json.loads(sent[4:]),{"action":s.ACTION})
            sock.makefile.return_value=response(b"a"*(s.MAX_REPLY+2))
            self.assertEqual(web.session_snapshot()["state"],"unavailable")


class SessionHTTPTest(unittest.TestCase):
    def test_management_handler_auth_no_cache_and_no_write(self):
        # The real handler over loopback, without binding a management NIC or
        # requesting the privileged socket. Shared HTTPS integration below the
        # same handler separately exercises TLS, Secure/HttpOnly and login.
        server=HTTPServer(("127.0.0.1",0),web.Handler)
        server.network=ipaddress.IPv4Network("127.0.0.0/8")
        server.interface="mgmt0";server.sessions=auth.Sessions()
        cookie="cardinal_session="+server.sessions.create()
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join,2)
        self.addCleanup(server.shutdown)
        rows,_=s.parse_dump(OUTBOUND,s.scope_for(CFG,INV))
        data=s.snapshot("ok",rows,sampled_at=100)
        def req(method,path,c=None,host=None):
            h={}
            if c:h["Cookie"]=c
            if host:h["Host"]=host
            peer=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            try:
                peer.request(method,path,headers=h)
                response=peer.getresponse()
                return response.status,dict(response.getheaders()),response.read().decode()
            finally:
                peer.close()
        original=Path.read_text
        def read(path,*args,**kwargs):
            return "123.0 0" if path==Path("/proc/uptime") else original(path,*args,**kwargs)
        with patch.object(web,"PORT",server.server_port), patch.object(web.Path,"read_text",autospec=True,side_effect=read), patch.object(web,"profile_name",return_value="bastion-f200"), patch.object(web,"version_string",return_value="0.1.30-dev"), patch.object(web,"session_snapshot",return_value=data) as sample, patch.object(web,"variant_page",return_value="<html><header></header><!--CARDINAL_SESSION_MONITOR--></html>"):
            self.assertEqual(req("GET",web.SESSION_API)[0],303)
            self.assertEqual(req("GET",web.SESSION_API,cookie,"not-this-host")[0],403)
            self.assertEqual(req("POST",web.SESSION_API,cookie)[0],405)
            sample.assert_not_called()
            code,headers,body=req("GET",web.SESSION_API,cookie)
            self.assertEqual(code,200)
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertEqual(headers["Content-Type"],"application/json")
            self.assertEqual(json.loads(body),data)
            self.assertNotIn("203.0.113.",body)
            code,_,body=req("GET",web.SESSION_PAGE,cookie)
            self.assertEqual(code,200)
            self.assertIn("Session Monitor",body)
            self.assertIn("192.0.2.8:41233",body)
            self.assertIn("Hidden",body)
            self.assertNotIn("203.0.113.",body)
            sample.return_value=s.snapshot("unavailable")
            self.assertEqual(req("GET",web.SESSION_API,cookie)[0],503)
