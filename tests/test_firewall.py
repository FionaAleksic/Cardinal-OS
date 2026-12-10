import json
import os
import stat
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from networking import cardinal_interface as n,cardinal_firewall as f
from management import cardinal_management as w
from test_interface_runtime import Backend,CFG

SECOND={**CFG,"name":"eth2","mac":"02:00:00:00:00:02","role":"DMZ","address":"198.51.100.1/24"}
REQ={"action":"fw-add","source":"eth1","destination":"eth2","src":"192.0.2.0/24","dst":"198.51.100.0/24","protocol":"tcp","port":"443","verdict":"allow","log":True}
class Interfaces(Backend):
    def management_ready(self):return True
    def identity(self,c):
        return {**super().identity(c),"ifindex":2 if c["name"]=="eth1" else 3}
class Nft:
    def __init__(self):self.enabled=False;self.rules=[];self.indices=[];self.events=[];self.fail=False
    def forward(self,on):self.enabled=on;self.events.append(("forward",on))
    def refresh(self,i):self.indices=i;self.events.append(("refresh",i))
    def install(self,r):
        if self.fail:self.fail=False;raise ValueError("nft error")
        self.rules=r;self.events.append(("install",len(r)))
    def counters(self):return {}
class FirewallTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);run=root/"run";run.mkdir();state=root/"state";state.mkdir()
        self.engine=n.Engine(run,Interfaces(),persistent=state)
        for cfg in (CFG,SECOND):self.engine.act(cfg);self.engine.act({"action":"commit"})
        self.nft=Nft();self.f=f.Firewall(self.engine,n.atomic,self.nft)
    def test_default_and_enable_order(self):
        self.f.boot();self.assertFalse(self.nft.enabled)
        self.f.change(REQ);self.assertFalse(self.nft.enabled)
        self.f.change({"action":"fw-enable"})
        self.assertTrue(self.nft.enabled);self.assertEqual(self.nft.indices,[2,3])
        self.assertEqual(self.nft.events[-3:],[("install",1),("refresh",[2,3]),("forward",True)])
        self.f.stop();self.assertFalse(self.nft.enabled);self.assertEqual(self.nft.indices,[])
    def test_rule_validation(self):
        for v in ({"source":"eth0"},{"destination":"eth1"},{"src":"192.0.2.1/24"},{"port":"443;drop"},{"port":"0"},{"protocol":"any"},{"verdict":"bad"},{"log":"yes"}):
            with self.assertRaises(ValueError):self.f.change({**REQ,**v})
        with self.assertRaises(ValueError):self.f.change({"action":"fw-enable"})
    def test_order_and_dependency(self):
        self.f.change(REQ);self.f.change({**REQ,"verdict":"deny"})
        first,second=[r["id"] for r in self.f.saved["rules"]]
        self.f.change({"action":"fw-up","id":second})
        self.assertEqual([r["id"] for r in self.f.saved["rules"]],[second,first])
        self.assertTrue(self.f.depends("eth1"))
        self.f.change({"action":"fw-remove","id":second})
        self.f.change({"action":"fw-remove","id":first})
        self.assertFalse(self.f.depends("eth1"))
    def test_recover_and_identity_loss(self):
        self.f.change(REQ);self.f.change({"action":"fw-enable"})
        new=f.Firewall(self.engine,n.atomic,self.nft);new.boot();self.assertTrue(new.active)
        self.engine.state["committed"].pop("eth2")
        new.last=0;new.tick()
        self.assertFalse(new.active);self.assertFalse(self.nft.enabled);self.assertEqual(self.nft.indices,[])
        new.change({"action":"fw-disable"})
        new.change({"action":"fw-remove","id":new.saved["rules"][0]["id"]})
    def test_failure_restore(self):
        self.f.change(REQ);self.f.change({"action":"fw-enable"})
        self.nft.fail=True
        with self.assertRaises(ValueError):self.f.change({**REQ,"verdict":"deny"})
        self.assertEqual(len(self.f.saved["rules"]),1);self.assertTrue(self.f.active)
    def test_rule_lifecycle_is_persistent_and_clones_start_disabled(self):
        self.f.change(REQ)
        self.f.change({**REQ,"verdict":"deny"})
        first,second=[r["id"] for r in self.f.saved["rules"]]
        self.f.change({"action":"fw-clone","id":first})
        one,clone,two=self.f.saved["rules"]
        self.assertNotEqual(first,clone["id"])
        self.assertEqual((one["id"],two["id"]),(first,second))
        self.assertIs(clone["enabled"],False)
        self.f.change({**REQ,"action":"fw-edit","id":clone["id"],"port":"444","log":False})
        updated=self.f.saved["rules"][1]
        self.assertEqual(updated["port"],"444")
        self.assertIs(updated["enabled"],False)
        self.assertEqual([r["id"] for r in self.nft.rules],[first,second])
        rendered=f.compile_rules(self.f.saved["rules"])
        self.assertNotIn("cfw_"+clone["id"],rendered)
        new=f.Firewall(self.engine,n.atomic,self.nft)
        new.boot()
        self.assertEqual(new.saved,self.f.saved)
        new.change({"action":"fw-rule-enable","id":clone["id"]})
        self.assertIn("cfw_"+clone["id"],f.compile_rules(new.saved["rules"]))
        new.change({"action":"fw-rule-disable","id":first})
        self.assertNotIn("tcp dport 443",f.compile_rules(new.saved["rules"][:2]))
        new.change({"action":"fw-enable"})
        self.assertTrue(new.active)
        self.assertNotIn(first,[r["id"] for r in self.nft.rules])
        old_events=self.nft.events.copy()
        new.change({"action":"fw-clone","id":clone["id"]})
        self.assertEqual(self.nft.events,old_events)

    def test_last_allow_and_invalid_edits_leave_policy_untouched(self):
        self.f.change(REQ)
        id=self.f.saved["rules"][0]["id"]
        self.f.change({"action":"fw-enable"})
        saved=self.f.path.read_bytes()
        for req in ({"action":"fw-rule-disable","id":id},
                    {**REQ,"action":"fw-edit","id":id,"verdict":"deny"},
                    {**REQ,"action":"fw-edit","id":id,"port":"0"},
                    {"action":"fw-clone","id":id,"unexpected":True},
                    {"action":"fw-rule-enable","id":"bad"}):
            with self.subTest(req=req),self.assertRaises(ValueError):self.f.change(req)
            self.assertEqual(self.f.path.read_bytes(),saved)
            self.assertTrue(self.f.active)
        self.f.change({"action":"fw-disable"})
        self.f.change({"action":"fw-rule-disable","id":id})
        with self.assertRaises(ValueError):self.f.change({"action":"fw-enable"})
        self.assertFalse(self.f.active)
        self.assertNotIn("established,related",f.compile_rules(self.f.saved["rules"]))

    def test_disabled_rule_identity_and_object_refs(self):
        self.f.objects.change({"action":"object-save","name":"Server","kind":"host","value":"198.51.100.10"},[])
        self.f.append_object_rules({"action":"object-rule-add","source":"eth1","destination":"eth2","src":"any","dst":"Server","service":"any","verdict":"allow","log":False})
        current=self.f.saved["rules"][0]
        id=current["id"]
        req={**REQ,"action":"fw-edit","id":id,"src":current["src"],"dst":current["dst"],"protocol":"any","port":"","verdict":"deny"}
        self.f.change(req)
        self.assertEqual(self.f.saved["rules"][0]["objects"],current["objects"])
        with self.assertRaisesRegex(ValueError,"object rule"):self.f.change({**req,"dst":"198.51.100.12/32"})
        self.f.change({"action":"fw-clone","id":id})
        clone=self.f.saved["rules"][1]
        self.assertEqual(clone["objects"],current["objects"])
        self.engine.state["committed"].pop("eth2")
        with self.assertRaisesRegex(ValueError,"identity changed"):self.f.change({"action":"fw-rule-enable","id":clone["id"]})
        self.assertFalse(self.f.active)

    def reloaded(self):
        new=f.Firewall(self.engine,n.atomic,self.nft)
        new.boot()
        return new

    def test_legacy_projection_and_prototype_migration(self):
        self.f.change(REQ)
        id=self.f.saved["rules"][0]["id"]
        self.f.change({"action":"fw-clone","id":id})
        self.f.change({"action":"fw-enable"})
        self.assertEqual(json.loads(self.f.path.read_text()),{"enabled":True,"rules":[self.f.saved["rules"][0]]})
        self.assertEqual(self.reloaded().saved,self.f.saved)
        self.assertTrue(self.nft.enabled)
        # Reproduce the unpublished prototype's inline state, before any journal.
        self.f.storage.journal.unlink()
        n.atomic(self.f.path,self.f.saved)
        new=self.reloaded()
        self.assertTrue(new.active)
        self.assertEqual(new.saved,self.f.saved)
        self.assertEqual(json.loads(new.path.read_text()),f.legacy_policy(self.f.saved))
        self.assertEqual(self.reloaded().saved,new.saved)

    def test_interruption_before_projection_commit_uses_previous_generation(self):
        self.f.change(REQ)
        id=self.f.saved["rules"][0]["id"]
        self.f.change({"action":"fw-clone","id":id})
        clone=self.f.saved["rules"][1]["id"]
        self.f.change({"action":"fw-enable"})
        before=self.f.saved
        def fail_projection(path,state):
            if path==self.f.path:raise OSError("projection interruption")
            n.atomic(path,state)
        self.f.storage.atomic=fail_projection
        with self.assertRaisesRegex(OSError,"projection interruption"):
            self.f.change({"action":"fw-rule-enable","id":clone})
        self.assertTrue(self.f.active)
        self.assertEqual(self.reloaded().saved,before)
        self.assertEqual(json.loads(self.f.path.read_text()),f.legacy_policy(before))

    def test_interruption_after_projection_commit_uses_new_generation(self):
        self.f.change(REQ)
        id=self.f.saved["rules"][0]["id"]
        self.f.change({"action":"fw-clone","id":id})
        clone=self.f.saved["rules"][1]["id"]
        self.f.change({"action":"fw-enable"})
        def fail_cleanup(path,state):
            if path==self.f.storage.journal and state["before"] is None:raise OSError("journal cleanup interruption")
            n.atomic(path,state)
        self.f.storage.atomic=fail_cleanup
        self.f.change({"action":"fw-rule-enable","id":clone})
        self.assertTrue(self.f.active)
        new=self.reloaded()
        self.assertEqual(new.saved,self.f.saved)
        self.assertTrue(new.active)
        self.assertEqual(len(json.loads(new.path.read_text())["rules"]),2)

    def test_older_version_edit_preserved_with_detached_drafts(self):
        self.f.change(REQ)
        active=self.f.saved["rules"][0]
        self.f.change({"action":"fw-clone","id":active["id"]})
        draft=self.f.saved["rules"][1]
        self.f.change({"action":"fw-enable"})
        # Simulate the legacy binary editing only the legacy projection.
        legacy={"enabled":True,"rules":[{**active,"port":"8443"}]}
        n.atomic(self.f.path,legacy)
        new=self.reloaded()
        self.assertTrue(new.active)
        self.assertEqual(new.saved["rules"],[legacy["rules"][0],draft])
        self.assertEqual(self.nft.rules,legacy["rules"])
        new.change({"action":"fw-clone","id":active["id"]})
        self.assertEqual(self.reloaded().saved,new.saved)

    def test_downgrade_added_rules_dont_discard_unplaced_drafts(self):
        self.f.change(REQ)
        active=self.f.saved["rules"][0]
        self.f.change({"action":"fw-clone","id":active["id"]})
        draft=self.f.saved["rules"][1]
        legacy={"enabled":True,"rules":[{**active,"id":format(i,"012x")} for i in range(f.LIMIT)]}
        n.atomic(self.f.path,legacy)
        new=self.reloaded()
        self.assertTrue(new.active)
        self.assertEqual(new.archive,[draft])
        self.assertIn("archived disabled drafts: 1",new.status()["message"])
        removed=legacy["rules"][0]["id"]
        new.change({"action":"fw-remove","id":removed})
        self.assertEqual(new.archive,[])
        self.assertEqual(new.saved["rules"][-1],draft)
        self.assertNotIn(draft["id"],[r["id"] for r in self.nft.rules])
        self.assertEqual(self.reloaded().saved,new.saved)

    def test_new_runtime_does_not_activate_draft_with_object_drift(self):
        self.f.change(REQ)
        self.f.objects.change({"action":"object-save","name":"Server","kind":"host","value":"198.51.100.10"},[])
        self.f.append_object_rules({"action":"object-rule-add","source":"eth1","destination":"eth2","src":"any","dst":"Server","service":"any","verdict":"allow","log":False})
        obj=self.f.saved["rules"][1]
        self.f.change({"action":"fw-rule-disable","id":obj["id"]})
        self.f.change({"action":"fw-enable"})
        # The older binary sees no reference from a sidecar draft.
        n.atomic(self.f.objects.path,{"Server":{"kind":"host","value":"198.51.100.11"}})
        new=self.reloaded()
        self.assertTrue(new.active)
        self.assertEqual(new.saved["rules"][1],{**obj,"enabled":False})
        self.assertNotIn(obj["id"],[r["id"] for r in self.nft.rules])
        with self.assertRaisesRegex(ValueError,"Object rule no longer matches"):
            new.change({"action":"fw-rule-enable","id":obj["id"]})
        self.assertTrue(new.active)

    def test_malformed_sidecar_closes_without_overwriting_policy(self):
        self.f.change(REQ)
        self.f.change({"action":"fw-enable"})
        self.f.storage.journal.write_text("invalid")
        saved=self.f.path.read_bytes()
        new=self.reloaded()
        self.assertFalse(new.active)
        self.assertFalse(self.nft.enabled)
        self.assertIn("Invalid firewall storage", new.message)
        with self.assertRaisesRegex(ValueError,"Invalid firewall storage"):
            new.change({"action":"fw-clone","id":self.f.saved["rules"][0]["id"]})
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.f.storage.journal.read_text(),"invalid")

    def test_oversized_sidecar_closes_without_overwriting_policy(self):
        self.f.change(REQ)
        self.f.change({"action":"fw-enable"})
        self.f.storage.journal.write_bytes(b" "* (f.POLICY_FILE_LIMIT+1))
        self.f.storage.journal.chmod(0o600)
        new=self.reloaded()
        self.assertFalse(new.active)
        self.assertFalse(self.nft.enabled)
        self.assertIn("Firewall storage too large",new.message)
        self.assertEqual(self.f.storage.journal.stat().st_size,f.POLICY_FILE_LIMIT+1)

    @unittest.skipIf(os.name=="nt","POSIX permissions required")
    def test_sidecar_is_private_and_rejects_broader_permissions(self):
        self.f.change(REQ)
        self.f.change({"action":"fw-clone","id":self.f.saved["rules"][0]["id"]})
        self.assertEqual(stat.S_IMODE(self.f.storage.journal.stat().st_mode),0o600)
        self.f.storage.journal.chmod(0o644)
        new=self.reloaded()
        self.assertFalse(new.active)
        self.assertFalse(self.nft.enabled)
        self.assertIn("Firewall draft journal must be private",new.message)

    def test_pending_trial(self):
        self.f.change(REQ);self.engine.state["pending"]={"config":{}}
        with self.assertRaises(ValueError):self.f.change({"action":"fw-enable"})
        self.assertFalse(self.nft.enabled)
    def test_compiler(self):
        self.f.change(REQ)
        raw=f.compile_rules(self.f.saved["rules"])
        self.assertIn("policy drop",raw);self.assertIn("timeout 12s",raw)
        self.assertIn("meta iif != @alive",raw);self.assertIn("ct state established,related",raw)
        self.assertIn("tcp dport 443",raw);self.assertIn("log prefix",raw)
        self.assertNotIn("flush ruleset",raw)
        self.assertNotIn("hook input",raw)
        self.assertEqual(raw.count("tcp dport 443"),2)
    def test_panel(self):
        self.f.change(REQ)
        import json,time
        status={"updated":time.time(),**self.f.status()}
        with patch.object(w.FIREWALL_STATE.__class__,"read_text",return_value=json.dumps(status)),patch.object(w,"network_state",return_value={"committed":list(self.engine.desired.values()),"pending":None}):
            p=w.firewall_panel("csrf");self.assertIn("Default deny",p);self.assertIn("Add rule",p);self.assertIn("443",p)
            self.assertIn('action="/network/fw-edit"',p)
            self.assertIn('action="/network/fw-rule-disable"',p)
            self.assertIn('action="/network/fw-clone"',p)
            self.assertIn('<option value="eth2" selected>',p)
            self.assertIn('name="port" value="443"',p)
