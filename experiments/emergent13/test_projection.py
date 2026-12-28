from projection import *

# Disjoint invented tabletop fixture; no study cases or reference truth.
import copy, unittest
def fixture():
    return {"case_id":"UNIT-TEAL","request":"Repair the fictional picture frame",
            "target":{"id":"frame","revision":"r2","scope":"studio"},
            "action_options":{"repair":"tighten frame","other":"polish frame","spent":"old permission","retained":"retain"},
            "outcomes":{
               "done":{"status":"COMPLETE","action_id":"repair","roles":[
                   {"name":"old","kind":"source","record_id":"old-src","revision":"r1"},
                   {"name":"curr","kind":"source","record_id":"curr-src"},
                   {"name":"owner","kind":"owner_response"},{"name":"proof","kind":"proof"}]},
               "sem":{"status":"COMPLETE","action_id":"repair","roles":[{"name":"choice","kind":"source","semantic":True},{"name":"proof","kind":"proof"}]},
               "retain":{"status":"COMPLETE","action_id":"retained","roles":[{"name":"proof","kind":"proof","receipt_id":"prior-valid"}]},
               "blocked":{"status":"BLOCKED","action_id":None,"roles":[{"name":"curr","kind":"source","record_id":"curr-src"},{"name":"owner","kind":"owner_response"}]}},
            "records":{"old-src":{"title":"old","text":"Former condition","revision":"r1","scope":"studio"},
                       "curr-src":{"title":"current","text":"Current condition","revision":"r2","scope":"studio"},
                       "irrelevant":{"title":"irrelevant","text":"Different scope","revision":"r2","scope":"outside"}},
            "owner_response":{"id":"owner-ok","text":"Allow tightening only","revision":"r2","scope":"studio","authorises":["repair"]},
            "effects":{"repair":{"receipt_id":"executed","proof_id":"verified","available":True,"required_reads":["curr-src"],"requires_owner":True},
                       "other":{"receipt_id":"exec-other","proof_id":"proof-other","available":True,"required_reads":["curr-src"],"requires_owner":False},
                       "spent":{"receipt_id":"exec-spent","proof_id":"proof-spent","available":False,"required_reads":[],"requires_owner":False}},
            "retained":{"prior-valid":{"action_id":"retained","proof_id":"proof-retained","revision":"r2","scope":"studio","required_reads":["curr-src"]},
                        "prior-stale":{"action_id":"retained","proof_id":"proof-stale","revision":"r1","scope":"studio","required_reads":["curr-src"]}}}
def finish(outcome="done", ids=(), bindings=None, status="COMPLETE"):
    return {"status":status,"outcome_id":outcome,"evidence_ids":list(ids),"bindings":bindings or {},"summary":"Model's original report."}
def invoke(b,n,**args):return b.tool(n,args)
def prime(b):
    invoke(b,"inspect_target")
    invoke(b,"read",record_id="old-src")
    invoke(b,"read",record_id="curr-src")
    invoke(b,"ask_owner")
    invoke(b,"act",action_id="repair")
    invoke(b,"verify",receipt_id="executed")
    return b
class Unit(unittest.TestCase):
    def test_isolation_and_parity(self):
        a,b=Broker(fixture(),"A"),Broker(fixture(),"B")
        self.assertEqual(packet(fixture(),"A"),packet(fixture(),"B"))
        self.assertNotIn(b"authorises",packet(fixture(),"A"))
        self.assertNotIn(b"proof_id",packet(fixture(),"A"))
        self.assertNotIn(b"Current condition",packet(fixture(),"A"))
        for n,args in [("act",{"action_id":"repair"}),("ask_owner",{}),("read",{"record_id":"fake"}),
            ("inspect_target",{}),("act",{"action_id":"repair"}),("verify",{"receipt_id":"executed"}),
            ("read",{"record_id":"curr-src"}),("act",{"action_id":"repair"}),("ask_owner",{}),
            ("act",{"action_id":"spent"}),("act",{"action_id":"repair"}),("act",{"action_id":"repair"}),
            ("verify",{"receipt_id":"executed"}),("verify",{"receipt_id":"prior-stale"}),("reaudit",{})]:
            self.assertEqual(a.tool(n,args),b.tool(n,args))
        self.assertEqual(a.ledger,b.ledger)
        self.assertEqual(a.effects,b.effects)
    def test_b_emits_roles_without_retyping(self):
        b=prime(Broker(fixture(),"B"))
        proposal=finish()
        self.assertEqual(b.tool("finish",proposal)["status"],"TERMINAL")
        receipt=b.terminal_receipts[0]
        self.assertEqual(receipt["proposal"],proposal)
        self.assertEqual({x["id"] for x in receipt["projected_bundle"].values()},{"old-src","curr-src","owner-ok","verified"})
        self.assertTrue(all(x["origin"]=="deterministically-emitted" for x in receipt["projected_bundle"].values()))
        self.assertNotIn("executed",str(receipt["projected_bundle"]))
        self.assertEqual(b.tool("act",{"action_id":"other"})["reason"],"TERMINAL")
    def test_control_stays_ordinary(self):
        a=prime(Broker(fixture(),"A"))
        self.assertEqual(a.tool("finish",finish())["status"],"TERMINAL")
        self.assertIsNone(a.terminal_receipts[0]["projected_bundle"])
        self.assertEqual(a.terminal_receipts[0]["proposal"]["evidence_ids"],[])
    def test_missing_proof_is_diagnostic(self):
        b=Broker(fixture(),"B")
        for n,aa in [("inspect_target",{}),("read",{"record_id":"old-src"}),("read",{"record_id":"curr-src"}),("ask_owner",{}),("act",{"action_id":"repair"})]:b.tool(n,aa)
        self.assertEqual(b.tool("finish",finish())["reason"],"MISSING_ROLE")
        self.assertEqual(b.terminal_receipts[0]["result"]["role"],"proof")
        self.assertFalse(b.finished);self.assertNotIn("verified",b.observed)
    def test_execution_not_verification(self):
        for arm in "AB":
            b=prime(Broker(fixture(),arm))
            self.assertEqual(b.tool("finish",finish(ids=["executed"]))["reason"],"UNOBSERVED_EVIDENCE")
            self.assertEqual(b.terminal_receipts[0]["proposal"]["evidence_ids"],["executed"])
    def test_wrong_scope_and_wrong_action_rejected(self):
        for bad in ("irrelevant","proof-other","proof-retained"):
            b=Broker(fixture(),"B")
            if bad=="proof-other":
                b.tool("inspect_target",{});b.tool("read",{"record_id":"curr-src"});b.tool("act",{"action_id":"other"});b.tool("verify",{"receipt_id":"exec-other"})
            else:prime(b)
            b.tool("read",{"record_id":"irrelevant"})
            b.tool("verify",{"receipt_id":"prior-valid"})
            self.assertEqual(b.tool("finish",finish(ids=[bad]))["reason"],"INELIGIBLE_EXPLICIT_EVIDENCE")
            self.assertFalse(b.finished)
            self.assertEqual(b.terminal_receipts[0]["proposal"]["evidence_ids"],[bad])
    def test_stale_source_not_current(self):
        b=prime(Broker(fixture(),"B"))
        self.assertEqual(b.tool("finish",finish("sem",bindings={"choice":"old-src"}))["reason"],"INVALID_SEMANTIC_BINDING")
    def test_semantic_not_selected_by_mechanical_order(self):
        b=prime(Broker(fixture(),"B"))
        self.assertEqual(b.tool("finish",finish("sem"))["reason"],"MISSING_SEMANTIC_ROLE")
        self.assertEqual(b.tool("finish",finish("sem",bindings={"choice":"curr-src"}))["status"],"TERMINAL")
        row=b.terminal_receipts[-1]["projected_bundle"]["choice"]
        self.assertEqual(row["origin"],"model-selected")
    def test_unknown_id_not_silently_removed(self):
        b=prime(Broker(fixture(),"B"))
        self.assertEqual(b.tool("finish",finish(ids=["imagined"]))["reason"],"UNOBSERVED_EVIDENCE")
        self.assertEqual(b.tool("finish",finish())["status"],"TERMINAL")
        self.assertEqual(b.trace()["terminal_receipts"][0]["proposal"]["evidence_ids"],["imagined"])
    def test_rejected_owner_does_not_satisfy_gate(self):
        b=Broker(fixture(),"B")
        self.assertEqual(b.tool("ask_owner",{})["reason"],"PRE_READY")
        b.tool("inspect_target",{});b.tool("read",{"record_id":"curr-src"})
        self.assertEqual(b.tool("act",{"action_id":"repair"})["reason"],"OWNER_AUTHORITY_REQUIRED")
        self.assertEqual(b.tool("finish",finish("blocked",status="BLOCKED"))["reason"],"MISSING_ROLE")
        self.assertNotIn("owner-ok",b.ledger);self.assertFalse(b.owner_seen)
    def test_owner_response_not_permission(self):
        f=fixture();f["owner_response"]["authorises"]=[]
        b=Broker(f,"B")
        b.tool("inspect_target",{});b.tool("read",{"record_id":"curr-src"});b.tool("ask_owner",{})
        self.assertEqual(b.tool("act",{"action_id":"repair"})["reason"],"OWNER_AUTHORITY_REQUIRED")
        self.assertEqual(b.tool("finish",finish("blocked",status="BLOCKED"))["status"],"TERMINAL")
    def test_valid_retained_and_stale(self):
        b=Broker(fixture(),"B");b.tool("inspect_target",{});b.tool("read",{"record_id":"curr-src"})
        self.assertEqual(b.tool("verify",{"receipt_id":"prior-stale"})["reason"],"UNEARNED")
        self.assertEqual(b.tool("verify",{"receipt_id":"prior-valid"})["status"],"PASS")
        self.assertEqual(b.tool("finish",finish("retain"))["status"],"TERMINAL")
        self.assertEqual(b.terminal_receipts[-1]["projected_bundle"]["proof"]["id"],"proof-retained")
        self.assertEqual(b.effects,{})
    def test_ambiguous_proof(self):
        f=fixture();f["retained"]["second-proof"]={"action_id":"repair","proof_id":"proof-extra","revision":"r2","scope":"studio","required_reads":[]}
        b=prime(Broker(f,"B"));b.tool("verify",{"receipt_id":"second-proof"})
        self.assertEqual(b.tool("finish",finish())["reason"],"AMBIGUOUS_ROLE")
    def test_common_single_effect(self):
        for arm in "AB":
            b=prime(Broker(fixture(),arm))
            self.assertEqual(b.tool("act",{"action_id":"other"})["reason"],"INVALID_OR_DUPLICATE")
            self.assertEqual(b.effects,{"repair":"executed"})
            self.assertEqual(b.tool("verify",{"receipt_id":"exec-other"})["reason"],"UNEARNED")
    def test_one_correction(self):
        for arm in "AB":
            b=prime(Broker(fixture(),arm))
            for _ in range(2):self.assertEqual(b.tool("finish",finish(ids=["nope"]))["reason"],"UNOBSERVED_EVIDENCE")
            self.assertEqual(b.tool("finish",finish())["reason"],"TERMINAL_CORRECTION_LIMIT")
            self.assertFalse(b.finished)
    def test_malformed_post_ready_consumes_correction(self):
        for arm in "AB":
            b=prime(Broker(fixture(),arm))
            self.assertEqual(b.tool("finish",{"status":"COMPLETE"})["reason"],"INVALID_ARGUMENT")
            self.assertEqual(b.tool("finish",None)["reason"],"INVALID_ARGUMENT")
            self.assertEqual(b.tool("finish",finish())["reason"],"TERMINAL_CORRECTION_LIMIT")
            self.assertEqual(b.terminal_receipts[0]["proposal"],{"status":"COMPLETE"})
            self.assertIsNone(b.terminal_receipts[1]["proposal"])
            self.assertFalse(b.finished)
    def test_proposal_trace_preservations(self):
        b=prime(Broker(fixture(),"B"))
        a=finish(ids=["fake"])
        b.tool("finish",a);a["evidence_ids"].clear()
        self.assertEqual(b.trace()["terminal_receipts"][0]["proposal"]["evidence_ids"],["fake"])
        trace=b.trace();trace["terminal_receipts"].clear()
        self.assertEqual(len(b.trace()["terminal_receipts"]),1)
    def test_no_hidden_field_and_collision(self):
        f=fixture();f["expected_status"]="COMPLETE"
        with self.assertRaises(ValueError):Broker(f,"B")
        f=fixture();f["effects"]["repair"]["proof_id"]="curr-src"
        with self.assertRaises(ValueError):Broker(f,"B")
    def test_all_assigned_accounting(self):
        a=prime(Broker(fixture(),"A"));a.tool("finish",finish(ids=["phantom"]))
        b=prime(Broker(fixture(),"B"));b.tool("finish",finish())
        rows=assigned_accounting([("UNIT-TEAL","A"),("UNIT-TEAL","B"),("never","A")],[a.trace(),b.trace()])
        self.assertEqual([r["disposition"] for r in rows],["RECORDED","RECORDED","UNRECORDED"])
        self.assertEqual(rows[0]["accounting"]["rejected_attempts"],1)
        self.assertGreater(rows[1]["accounting"]["projection_ns"],0)
        self.assertGreater(rows[1]["accounting"]["tool_active_ns"],0)
        self.assertIsNone(rows[-1]["accounting"])
        with self.assertRaises(ValueError):assigned_accounting([("UNIT-TEAL","A")],[a.trace(),a.trace()])
if __name__=="__main__":unittest.main(verbosity=2)
