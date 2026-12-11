import http.client
import json
import re
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch
from management import cardinal_auth as auth
from management import cardinal_management as web

class AuthTest(unittest.TestCase):
    def test_password(self):
        with patch.object(auth,"ROUNDS",1000):
            a=auth.record("long-test-password")
            b=auth.record("long-test-password")
            self.assertNotEqual(a,b)
            self.assertTrue(auth.verify("long-test-password",a))
            self.assertFalse(auth.verify("wrong",a))
            self.assertNotIn("long-test-password",json.dumps(a))
            with self.assertRaises(ValueError): auth.record("short")
    def test_sessions(self):
        s=auth.Sessions()
        with patch.object(auth.time,"monotonic",return_value=1):
            t=s.create()
            self.assertIsNotNone(s.get("cardinal_session="+t)[1])
            s.revoke(t)
            self.assertIsNone(s.get("cardinal_session="+t)[1])
            t=s.create()
        with patch.object(auth.time,"monotonic",return_value=1802):
            self.assertIsNone(s.get("cardinal_session="+t)[1])
    def test_throttle(self):
        a=auth.Attempts()
        with patch.object(auth.time,"monotonic",return_value=1):
            for _ in range(8): self.assertTrue(a.allow())
            self.assertFalse(a.allow())
        with patch.object(auth.time,"monotonic",return_value=62):
            self.assertTrue(a.allow())

class HTTPSIntegrationTest(unittest.TestCase):
    def test_login_api_logout(self):
        import ipaddress
        import os
        from urllib.parse import urlencode
        exe=shutil.which("openssl")
        if not exe:
            fallback=Path(r"C:\Program Files\Git\usr\bin\openssl.exe")
            if fallback.is_file(): exe=str(fallback)
        self.assertIsNotNone(exe,"OpenSSL is required for integration test")
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth,"ROUNDS",1000):
            root=Path(tmp)
            subprocess.run([exe,"req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1","-keyout",str(root/"server.key"),"-out",str(root/"server.crt")],check=True,capture_output=True,timeout=30)
            srv=HTTPServer(("127.0.0.1",0),web.Handler)
            srv.network=ipaddress.IPv4Network("127.0.0.0/8")
            srv.interface="test0"
            srv.credentials=auth.record("long-test-password")
            srv.sessions=auth.Sessions()
            srv.login_tokens=auth.Sessions()
            srv.attempts=auth.Attempts()
            srv.socket=auth.context(root).wrap_socket(srv.socket,server_side=True)
            ctx=ssl.create_default_context(cafile=str(root/"server.crt"))
            port=srv.server_port
            origin=f"https://127.0.0.1:{port}"
            thread=threading.Thread(target=srv.serve_forever,daemon=True)
            original_read=Path.read_text
            def read_runtime(path,*args,**kwargs):
                return "123.0 0" if path==Path("/proc/uptime") else original_read(path,*args,**kwargs)
            with patch.object(web,"PORT",port),patch.object(web,"profile_name",return_value="foundation"),patch.object(web,"version_string",return_value="0.1.10-dev"),patch.object(web.Path,"read_text",autospec=True,side_effect=read_runtime):
                thread.start()
                def req(method,path,form=None,cookie=None,source=origin):
                    h={}
                    if cookie: h["Cookie"]=cookie
                    if form is not None:
                        h.update({"Content-Type":"application/x-www-form-urlencoded","Origin":source})
                    c=http.client.HTTPSConnection("127.0.0.1",port,context=ctx,timeout=5)
                    try:
                        c.request(method,path,body=urlencode(form) if form is not None else None,headers=h)
                        r=c.getresponse()
                        return r.status,dict(r.getheaders()),r.read().decode()
                    finally: c.close()
                def challenge():
                    code,h,b=req("GET","/login")
                    self.assertEqual(code,200)
                    self.assertEqual(h["Referrer-Policy"],"same-origin")
                    return h["Set-Cookie"].split(";")[0],re.search(r'name="csrf" value="([^"]+)"',b).group(1)
                try:
                    self.assertEqual(req("GET","/api/v1/status")[0],303)
                    ck,csrf=challenge()
                    self.assertEqual(req("POST","/login",{"username":"admin","password":"long-test-password","csrf":csrf},ck,"https://wrong.example")[0],403)
                    self.assertEqual(req("POST","/login",{"username":"admin","password":"wrong","csrf":csrf},ck)[0],401)
                    ck,csrf=challenge()
                    code,h,b=req("POST","/login",{"username":"admin","password":"long-test-password","csrf":csrf},ck)
                    self.assertEqual(code,303)
                    for flag in ("Secure","HttpOnly","SameSite=Strict"): self.assertIn(flag,h["Set-Cookie"])
                    session=h["Set-Cookie"].split(";")[0]
                    code,h,b=req("GET","/api/v1/status",cookie=session)
                    self.assertEqual(code,200)
                    self.assertTrue(json.loads(b)["read_only"])
                    # Update operations require authentication, exact origin and CSRF.
                    with patch.object(web,"profile_name",return_value="bastion-f200"),patch.object(web,"update_request") as update:
                        self.assertEqual(req("POST","/update/check",{"csrf":"bad"})[0],403)
                        self.assertEqual(req("POST","/update/check",{"csrf":"bad"},session)[0],403)
                        _,stored=srv.sessions.get(session)
                        self.assertEqual(req("POST","/update/check",{"csrf":stored[1]},session,"https://wrong.example")[0],403)
                        update.assert_not_called()
                        self.assertEqual(req("POST","/update/check",{"csrf":stored[1]},session)[0],303)
                        update.assert_called_once_with(b"C",b"")

                    with patch.object(web,"profile_name",return_value="bastion-f200"),patch.object(web,"config_store",return_value=root):
                        from test_config_files import SAMPLE
                        _,stored=srv.sessions.get(session)
                        body=(b"--BOUND\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n"+stored[1].encode()+b"\r\n"
                              b"--BOUND\r\nContent-Disposition: form-data; name=\"package\"; filename=\"startup.conf\"\r\n"
                              b"Content-Type: application/octet-stream\r\n\r\n"+SAMPLE+b"\r\n--BOUND--\r\n")
                        def upload(cookie,source):
                            c=http.client.HTTPSConnection("127.0.0.1",port,context=ctx,timeout=5)
                            try:
                                c.request("POST","/config/upload",body=body,headers={"Cookie":cookie,"Origin":source,"Content-Type":"multipart/form-data; boundary=BOUND"})
                                r=c.getresponse();r.read();return r.status
                            finally: c.close()
                        self.assertEqual(upload("",origin),403)
                        self.assertEqual(upload(session,"https://wrong.example"),403)
                        self.assertEqual(upload(session,origin),303)
                        item=next(iter(web.config_index(root)["files"]))
                        self.assertEqual(req("GET","/config/download?id="+item)[0],303)
                        code,h,b=req("GET","/config/download?id="+item,cookie=session)
                        self.assertEqual(code,200)
                        self.assertEqual(b.encode(),SAMPLE)
                        self.assertIn("attachment",h["Content-Disposition"])
                        self.assertEqual(req("POST","/config/select",{"csrf":"bad","id":item},session)[0],403)
                        self.assertEqual(req("POST","/config/select",{"csrf":stored[1],"id":item},session)[0],303)
                        self.assertEqual(web.config_index(root)["draft"],item)
                        self.assertEqual(req("GET","/api/v1/config/draft")[0],303)
                        code,h,b=req("GET","/api/v1/config/draft",cookie=session)
                        self.assertEqual(code,200)
                        draft=json.loads(b)
                        self.assertEqual(draft["state"],"draft-only")
                        obj=next(r for r in draft["records"] if r["kind"]=="address")
                        fields={"csrf":"bad","id":item,"line":str(obj["line"]),"value":"192.0.2.9"}
                        self.assertEqual(req("POST","/config/edit",fields,session)[0],403)
                        fields["csrf"]=stored[1]
                        self.assertEqual(req("POST","/config/edit",fields,session,"https://wrong.example")[0],403)
                        self.assertEqual(req("POST","/config/edit",fields,session)[0],303)
                        new=web.config_index(root)["draft"]
                        self.assertNotEqual(item,new)
                        code,h,b=req("GET","/config/download?id="+new,cookie=session)
                        self.assertEqual(code,200)
                        self.assertEqual(b.encode(),SAMPLE.replace(b"address-object TEST 192.0.2.2",b"address-object TEST 192.0.2.9"))
                        self.assertEqual(req("POST","/config/edit",fields,session)[0],400)
                        f={"csrf":"bad","id":new,"kind":"address","name":"NEW","value":"192.0.2.33"}
                        self.assertEqual(req("POST","/config/object-add",f,session)[0],403)
                        f["csrf"]=stored[1]
                        self.assertEqual(req("POST","/config/object-add",f,session,"https://wrong.example")[0],403)
                        self.assertEqual(req("POST","/config/object-add",f,session)[0],303)
                        current=web.config_index(root)["draft"]
                        self.assertNotEqual(current,new)
                        self.assertTrue(any(r["name"]=="NEW" for r in web.draft_current(root)["records"]))
                        self.assertEqual(req("POST","/config/object-add",f,session)[0],400)
                        self.assertEqual(req("POST","/config/object-remove",{"csrf":stored[1],"id":current,"kind":"address","name":"NEW"},session)[0],303)
                        self.assertFalse(any(r["name"]=="NEW" for r in web.draft_current(root)["records"]))
                        with patch.object(web,"network_request") as net:
                            f={"csrf":"bad","nic":"eth1|00:11:22:33:44:55","role":"LAN","address":"192.0.2.1/24","mtu":"1500"}
                            self.assertEqual(req("POST","/network/apply",f,session)[0],403)
                            f["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/apply",f,session,"https://wrong.example")[0],403)
                            self.assertEqual(req("POST","/network/apply",f)[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/apply",f,session)[0],303)
                            net.assert_called_once_with({"action":"apply","name":"eth1","mac":"00:11:22:33:44:55","role":"LAN","address":"192.0.2.1/24","mtu":1500})
                            net.reset_mock()
                            v={**f,"vid":"100","address":"198.51.100.1/24"}
                            self.assertEqual(req("POST","/network/vlan",v,session)[0],303)
                            net.assert_called_once_with({"action":"vlan","name":"cvlan100","parent":"eth1","vlan_id":100,"mac":"00:11:22:33:44:55","role":"LAN","address":"198.51.100.1/24","mtu":1500})
                            net.reset_mock()
                            pool={"csrf":"bad","name":"eth1","start":"192.0.2.100","end":"192.0.2.150","lease":"3600","dns":""}
                            self.assertEqual(req("POST","/network/dhcp-save",pool,session)[0],403)
                            pool["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/dhcp-save",pool,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/dhcp-save",pool,session)[0],303)
                            net.assert_called_once_with({"action":"dhcp-save","name":"eth1","start":"192.0.2.100","end":"192.0.2.150","lease":3600,"dns":[]})
                            net.reset_mock()
                            route={"csrf":"bad","name":"eth1","destination":"198.51.100.0/24","gateway":"192.0.2.254","metric":"100"}
                            self.assertEqual(req("POST","/network/route-add",route,session)[0],403)
                            route["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/route-add",route,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/route-add",route,session)[0],303)
                            net.assert_called_once_with({"action":"route-add","name":"eth1","destination":"198.51.100.0/24","gateway":"192.0.2.254","metric":100})
                            net.reset_mock()
                            fw={"csrf":"bad","source":"eth1","destination":"eth2","src":"192.0.2.0/24","dst":"198.51.100.0/24","protocol":"icmp","port":"","verdict":"allow","log":"yes"}
                            self.assertEqual(req("POST","/network/fw-add",fw,session)[0],403)
                            fw["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/fw-add",fw,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/fw-add",fw,session)[0],303)
                            net.assert_called_once_with({"action":"fw-add","source":"eth1","destination":"eth2","src":"192.0.2.0/24","dst":"198.51.100.0/24","protocol":"icmp","port":"","verdict":"allow","log":True})
                            net.reset_mock()
                            change={**fw,"id":"0123456789ab","csrf":"bad"}
                            self.assertEqual(req("POST","/network/fw-edit",change,session)[0],403)
                            change["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/fw-edit",change)[0],403)
                            self.assertEqual(req("POST","/network/fw-edit",change,session,"https://wrong.example")[0],403)
                            self.assertEqual(req("POST","/network/fw-edit",{**change,"extra":"x"},session)[0],400)
                            net.assert_not_called()
                            code,headers,_=req("POST","/network/fw-edit",change,session)
                            self.assertEqual(code,303)
                            self.assertIn(("Location",web.FIREWALL_PAGE),list(headers.items()))
                            net.assert_called_once_with({**{k:v for k,v in change.items() if k not in ("csrf","log")},"action":"fw-edit","log":True})
                            for op in ("fw-clone","fw-rule-enable","fw-rule-disable"):
                                net.reset_mock()
                                fields={"id":change["id"],"csrf":"bad"}
                                self.assertEqual(req("POST","/network/"+op,fields,session)[0],403)
                                net.assert_not_called()
                                fields["csrf"]=stored[1]
                                self.assertEqual(req("POST","/network/"+op,fields,session)[0],303)
                                net.assert_called_once_with({"action":op,"id":change["id"]})
                            net.reset_mock()
                            nat={"csrf":"bad","mode":"dnat","lan":"eth1","wan":"eth2","network":"198.51.100.0/24","protocol":"tcp","external":"8443","target":"192.0.2.20","internal":"443"}
                            self.assertEqual(req("POST","/network/nat-add",nat,session)[0],403)
                            nat["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/nat-add",nat,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/nat-add",nat,session)[0],303)
                            net.assert_called_once_with({"action":"nat-add","mode":"dnat","lan":"eth1","wan":"eth2","network":"198.51.100.0/24","protocol":"tcp","external":8443,"target":"192.0.2.20","internal":443})
                            net.reset_mock()
                            wan={"csrf":"bad","lan":"eth1","wan":"eth2","gateway":"198.51.100.254"}
                            self.assertEqual(req("POST","/network/wan-save",wan,session)[0],403)
                            wan["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/wan-save",wan,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/wan-save",wan,session)[0],303)
                            net.assert_called_once_with({"action":"wan-save","lan":"eth1","wan":"eth2","gateway":"198.51.100.254"})
                            net.reset_mock()
                            self.assertEqual(req("POST","/network/wan-discover",{"csrf":"bad"},session)[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/wan-discover",{"csrf":stored[1]},session)[0],303)
                            net.assert_called_once_with({"action":"wan-discover"})
                            net.reset_mock()
                            dynamic={"csrf":"bad","nic":"eth2|02:00:00:00:00:02"}
                            self.assertEqual(req("POST","/network/dynamic-save",dynamic,session)[0],403)
                            dynamic["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/dynamic-save",dynamic,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/dynamic-save",dynamic,session)[0],303)
                            net.assert_called_once_with({"action":"dynamic-save","name":"eth2","mac":"02:00:00:00:00:02"})
                            net.reset_mock()
                            uplink={"csrf":"bad","lan":"eth1"}
                            self.assertEqual(req("POST","/network/uplink-enable",uplink,session)[0],403)
                            uplink["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/uplink-enable",uplink,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/uplink-enable",uplink,session)[0],303)
                            net.assert_called_once_with({"action":"uplink-enable","lan":"eth1"})
                            net.reset_mock()
                            dns={"csrf":"bad","mode":"static","servers":"198.51.100.1, 198.51.100.2"}
                            self.assertEqual(req("POST","/network/dns-save",dns,session)[0],403)
                            dns["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/dns-save",dns,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/dns-save",dns,session)[0],303)
                            net.assert_called_once_with({"action":"dns-save","mode":"static","servers":["198.51.100.1","198.51.100.2"]})
                            net.reset_mock()
                            zone={"csrf":"bad","zone":"Office"}
                            self.assertEqual(req("POST","/network/zone-add",zone,session)[0],403)
                            zone["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/zone-add",zone,session,"https://wrong.example")[0],403)
                            net.assert_not_called()
                            self.assertEqual(req("POST","/network/zone-add",zone,session)[0],303)
                            net.assert_called_once_with({"action":"zone-add","zone":"Office"})
                        with patch.object(web,"network_request") as net:
                            obj={"csrf":"bad","name":"Server","kind":"host","value":"192.0.2.5"}
                            self.assertEqual(req("POST","/network/object-save",obj,session)[0],403)
                            obj["csrf"]=stored[1]
                            self.assertEqual(req("POST","/network/object-save",obj,session,"https://wrong.example")[0],403)
                            code,headers,_=req("POST","/network/object-save",obj,session)
                            self.assertEqual(code,303)
                            target=dict(headers)["Location"]
                            from importlib.util import module_from_spec,spec_from_file_location
                            source=Path(__file__).resolve().parents[1]/"profiles"/"bastion-f200"/"web.py"
                            spec=spec_from_file_location("test_bastion_object_redirect",source)
                            variant=module_from_spec(spec)
                            spec.loader.exec_module(variant)
                            self.assertEqual(variant.route(target),("Configuration","Object","Address/Geo IP","Address"))
                            with patch.object(web,"_variant",variant):
                                self.assertEqual(req("GET",target,cookie=session)[0],200)
                            net.assert_called_once_with({"action":"object-save","name":"Server","kind":"host","value":"192.0.2.5"})
                            net.reset_mock()
                            rule={"csrf":stored[1],"source":"LAN","destination":"DMZ","src":"0.0.0.0/0","dst":"0.0.0.0/0","protocol":"tcp","port":"443","verdict":"allow","log":"no"}
                            self.assertEqual(req("POST","/network/zone-rule-add",rule,session)[0],303)
                            net.assert_called_once_with({"action":"zone-rule-add","source":"LAN","destination":"DMZ","src":"0.0.0.0/0","dst":"0.0.0.0/0","protocol":"tcp","port":"443","verdict":"allow","log":False})














                    code,h,b=req("GET","/",cookie=session)
                    self.assertEqual(code,200)
                    csrf=re.search(r'name="csrf" value="([^"]+)"',b).group(1)
                    self.assertEqual(req("POST","/logout",{"csrf":"wrong"},session)[0],403)
                    self.assertEqual(req("POST","/logout",{"csrf":csrf},session)[0],303)
                    self.assertEqual(req("GET","/api/v1/status",cookie=session)[0],303)
                finally:
                    srv.shutdown();thread.join(5);srv.server_close()
