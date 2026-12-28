"""Disjoint structural transport tests, no provider calls/workload/scorer."""
import argparse
import copy
import datetime as dt
import subprocess
import sys
import hashlib
import json
import pathlib
import tempfile
import time
import unittest
from unittest.mock import patch
import campaign_runner as r
import projection as p
import preflight as pf
from test_projection import fixture
from native_mock_check import SEQ

def order():
    return [f"UNITBIND{i}-{a}" for i in range(8) for a in ("AB" if i%2==0 else "BA")]
def usage(_):
    return {"prompt_tokens":10,"completion_tokens":1,"total_tokens":11}
BEFORE="2026-12-28T23:00:00Z"
LATEST="2026-12-29T03:00:00Z"
ROLLOVER=dt.datetime(2026,12,29,0,0,tzinfo=dt.timezone.utc)
def activation():
    return r.window("a"*32,BEFORE,LATEST)
def system_for_date(base,day):
    start=r.SYSTEM_DATE_OFFSET;end=start+len(r.SYSTEM_BASE_DATE)
    return base[:start]+day.strftime("%a %b %d %Y").encode()+base[end:]
class Unit(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.parent=pathlib.Path(self.tmp.name)/"one"
    def tearDown(self):self.tmp.cleanup()
    def test_exclusive_and_order(self):
        c=r.Claims(self.parent,order(),usage)
        with self.assertRaises(FileExistsError):r.Claims(self.parent,order(),usage)
        with self.assertRaises(r.Hold):c.begin(order()[1])
        c.begin(order()[0])
        with self.assertRaises(r.Hold):c.begin(order()[1])
        c.stop("unit")
        with self.assertRaises(r.Hold):c.end()
        self.assertEqual(c.status()[0]["status"],"started_not_terminal")
        self.assertEqual(sum(x["status"]=="not_started" for x in c.status()),15)
    def test_one_admission_one_settlement_and_cap(self):
        c=r.Claims(self.parent,order(),usage);c.begin(order()[0])
        q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"tools":[]}
        with patch.object(pf,"WIRE_SHA",p.digest([])):
            c.admit(q)
            with self.assertRaises(r.Hold):c.admit(q)
            with self.assertRaises(r.Hold):c.end()
            c.settle(b"")
            with self.assertRaises(r.Hold):c.settle(b"")
            for _ in range(p.CASE_LIMIT-1):c.admit(q);c.settle(b"")
            with self.assertRaises(r.Hold):c.admit(q)
        c.end()
        self.assertEqual(c.status()[0]["reported_usage_known"]["total_tokens"],32*11)
        self.assertEqual(c.status()[0]["settled"],32)
    def test_complete_measurement_without_accepted_terminal(self):
        c=r.Claims(self.parent,order(),usage);c.begin(order()[0])
        q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"tools":[]}
        with patch.object(pf,"WIRE_SHA",p.digest([])):
            c.admit(q);c.settle(b"")
        c.end(accepted_terminal=False)
        row=c.status()[0]
        self.assertEqual(row["status"],"measured_no_terminal")
        self.assertTrue(row["usage_complete"])
        self.assertEqual(row["reported_usage_known"]["total_tokens"],11)
        c.begin(order()[1])
        self.assertEqual(c.status()[1]["status"],"started_not_terminal")
    def test_unsettled_unknown_and_unstarted(self):
        c=r.Claims(self.parent,order(),usage);c.begin(order()[0])
        q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"tools":[]}
        with patch.object(pf,"WIRE_SHA",p.digest([])):c.admit(q)
        c.stop("unit")
        row=c.status()[0]
        self.assertEqual(row["unsettled"],1)
        self.assertFalse(row["usage_complete"]);self.assertEqual(row["settled"],0)
        self.assertIsNone(row["active_seconds"])
        self.assertEqual(c.status()[1]["status"],"not_started")
    def test_campaign_continues_measured_rejection(self):
        import types
        m={"binding":{"order":order()},"activation":activation()}
        seen=[]
        def complete_case(runtime,parts,case,arm,claim,key):
            seen.append(claim.current)
            q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"tools":[]}
            claim.admit(q);claim.settle(b"")
            claim.write(claim.current+".execution.json",{"active_seconds":0.25,"measurement_complete":True})
            claim.end(accepted_terminal=len(seen)>1)
        cases={i.rsplit("-",1)[0]:{} for i in order()}
        with patch.object(r,"utc_now",return_value=ROLLOVER),patch.object(r,"run_case",side_effect=complete_case),patch.object(pf,"WIRE_SHA",p.digest([])):
            r.campaign(m,cases,(None,types.SimpleNamespace(validate_sse=usage),None,None,None),
                self.parent.parent,self.parent,"OFFLINE-MOCK-NOT-A-CREDENTIAL","synthetic")
        status=json.loads((self.parent/"campaign-status.json").read_bytes())
        self.assertEqual(seen,order())
        self.assertEqual(status["disposition"],"completed")
        self.assertEqual([row["status"] for row in status["rows"]],["measured_no_terminal"]+["terminal"]*15)
        self.assertEqual(status["admitted"],16);self.assertEqual(status["settled"],16)
        self.assertEqual(sum(row["reported_usage_known"]["total_tokens"] for row in status["rows"]),176)
        self.assertEqual(sum(row["active_seconds"] for row in status["rows"]),4)
    def test_campaign_failure_retains_all_assignments(self):
        # Stub the native operation only; verify the real orchestration finally.
        import types
        m={"binding":{"order":order()},"activation":activation()}
        seen=[]
        def fail_case(runtime,parts,case,arm,claim,key):
            seen.append(claim.current)
            claim.write(claim.current+".execution.json",{"active_seconds":0.25})
            raise r.Hold("disjoint mock stop")
        cases={i.rsplit("-",1)[0]:{} for i in order()}
        with patch.object(r,"utc_now",return_value=ROLLOVER),patch.object(r,"run_case",side_effect=fail_case):
            with self.assertRaises(r.Hold):
                r.campaign(m,cases,(None,types.SimpleNamespace(validate_sse=usage),None,None,None),
                    self.parent.parent,self.parent,"OFFLINE-MOCK-NOT-A-CREDENTIAL","synthetic")
        status=json.loads((self.parent/"campaign-status.json").read_bytes())
        self.assertEqual(seen,[order()[0]])
        self.assertEqual(status["assigned"],16)
        self.assertEqual(status["disposition"],"campaign_stopped")
        self.assertEqual([row["status"] for row in status["rows"]],["started_not_terminal"]+["not_started"]*15)
        self.assertEqual(status["rows"][0]["active_seconds"],0.25)
        self.assertTrue((self.parent/(order()[0]+".halt")).is_file())
    def test_fixed_order_shape(self):
        for bad in (order()[:-1],order()[:-1]+[order()[0]],order()[:-1]+["../outside"]):
            with self.assertRaises(r.Hold):r.Claims(self.parent,bad,usage)
        self.assertFalse(self.parent.exists())
    def test_total_cap(self):
        c=r.Claims(self.parent,order(),usage);c.begin(order()[0]);c.total=p.TOTAL_LIMIT
        q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"tools":[]}
        with patch.object(pf,"WIRE_SHA",p.digest([])):
            with self.assertRaises(r.Hold):c.admit(q)
    def test_guard_exact_schema_first_packet_and_system(self):
        base=b"disjoint\nToday's date: "+r.SYSTEM_BASE_DATE+b"\nrest"
        offset=base.index(r.SYSTEM_BASE_DATE);packet="disjoint-packet"
        q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"stream_options":{"include_usage":True},
           "tools":[],"messages":[{"role":"system","content":base.decode()},{"role":"user","content":packet}]}
        with patch.object(pf,"WIRE_SHA",p.digest([])),patch.object(r,"SYSTEM_BASE_SHA",r.sha(base)),patch.object(r,"SYSTEM_DATE_OFFSET",offset),patch.object(r,"SYSTEM_LENGTH",len(base)),patch.object(r,"utc_now",return_value=ROLLOVER-dt.timedelta(seconds=1)):
            def pin():return r.SessionPin(dt.date(2026,12,28),time.monotonic()+100)
            r.guard_request(None,q,pin(),packet,True)
            for mutation in ("wrong_system","wrong_packet","wrong_schema","extra_message","extra_field","cap","wrong_date","wrong_static"):
                bad=copy.deepcopy(q)
                if mutation=="wrong_system":bad["messages"][0]["content"]="wrong"
                if mutation=="wrong_packet":bad["messages"][1]["content"]="wrong"
                if mutation=="wrong_schema":bad["tools"]=[{}]
                if mutation=="extra_message":bad["messages"].append({"role":"assistant","content":"x"})
                if mutation=="extra_field":bad["fallback"]=True
                if mutation=="cap":bad["max_completion_tokens"]=999999
                if mutation=="wrong_date":bad["messages"][0]["content"]=base.replace(r.SYSTEM_BASE_DATE,b"Tue Dec 29 2026").decode()
                if mutation=="wrong_static":bad["messages"][0]["content"]=base.replace(b"rest",b"test").decode()
                with self.assertRaises(r.Hold):r.guard_request(None,bad,pin(),packet,True)
    def test_rolling_activation_window_and_parent_gate(self):
        m={"activation":activation()}
        args=argparse.Namespace(manifest_sha256=p.digest(m),dedicated_free_confirmed=True,
          approval_ref="https://github.com/8ft0-ai/emergent/issues/13#issuecomment-0000000000",fresh_parent=self.parent)
        for now in (ROLLOVER-dt.timedelta(seconds=1),ROLLOVER,ROLLOVER+dt.timedelta(seconds=1)):
            with patch.object(r,"utc_now",return_value=now):
                r.activation_guard(args,m)
                for k,bad in (("manifest_sha256","x"),("dedicated_free_confirmed",False),("approval_ref","https://github.com/8ft0-ai/agent-harness-lab/issues/42#issuecomment-1")):
                    copyargs=copy.copy(args);setattr(copyargs,k,bad)
                    with self.assertRaises(r.Hold):r.activation_guard(copyargs,m)
        for now in (r.parse_utc(BEFORE)-dt.timedelta(seconds=1),r.parse_utc(LATEST),r.parse_utc(LATEST)+dt.timedelta(seconds=1)):
            with patch.object(r,"utc_now",return_value=now):
                with self.assertRaises(r.Hold):r.activation_guard(args,m)
        self.parent.mkdir()
        with patch.object(r,"utc_now",return_value=ROLLOVER):
            with self.assertRaises(r.Hold):r.activation_guard(args,m)
            # Even a new nonce & valid digest cannot release the fixed parent.
            second={"activation":r.window("b"*32,BEFORE,LATEST)}
            args.manifest_sha256=p.digest(second)
            with self.assertRaises(r.Hold):r.activation_guard(args,second)
    def test_invalid_windows(self):
        for nonce,a,b in (("not-unique",BEFORE,LATEST),("a"*32,LATEST,BEFORE),("a"*32,BEFORE,"2026-12-29T03:00:01Z"),("a"*32,BEFORE,"2026-12-29T03:00:00+00:00"),("a"*32,"2026-02-30T23:00:00Z",LATEST)):
            with self.assertRaises(r.Hold):r.window(nonce,a,b)
    def test_native_system_date_rollover(self):
        base=b"disjoint\nToday's date: "+r.SYSTEM_BASE_DATE+b"\nrest"
        offset=base.index(r.SYSTEM_BASE_DATE)
        with patch.object(r,"SYSTEM_BASE_SHA",r.sha(base)),patch.object(r,"SYSTEM_DATE_OFFSET",offset),patch.object(r,"SYSTEM_LENGTH",len(base)):
            check_observed_rollover(base)
    def test_budget_deadline_admission_and_hard_watchdog(self):
        c=r.Claims(self.parent,order(),usage,deadline=time.monotonic()+10)
        c.begin(order()[0]);c.deadline=time.monotonic()-1
        q={"model":p.MODEL,"stream":True,"max_completion_tokens":p.MAX_COMPLETION,"tools":[]}
        with patch.object(pf,"WIRE_SHA",p.digest([])):
            with self.assertRaises(r.Hold):c.admit(q)
        self.assertEqual(c.status()[0]["admitted"],0)
        test=subprocess.run([sys.executable,"-B","-c","import time,campaign_runner as r; r.hard_timer(time.monotonic()+0.1); time.sleep(5)"],timeout=2)
        self.assertEqual(test.returncode,124)

def check_observed_rollover(base):
    """Apply the exact production guard; only date bytes are altered in vitro."""
    launch=dt.date(2026,12,28);next_day=launch+dt.timedelta(days=1)
    before=ROLLOVER-dt.timedelta(seconds=1);deadline=time.monotonic()+100
    base=system_for_date(base,launch)
    next_raw=system_for_date(base,next_day)
    first=r.SessionPin(launch,deadline)
    with patch.object(r,"utc_now",return_value=before):first.check(base.decode(),True)
    with patch.object(r,"utc_now",return_value=ROLLOVER):
        first.check(base.decode(),False)
        # Within an established native session a changing date is a drift.
        with unittest.TestCase().assertRaises(r.Hold):first.check(next_raw.decode(),False)
        r.SessionPin(next_day,deadline).check(next_raw.decode(),True)
        # Native startup itself could straddle midnight.
        r.SessionPin(launch,deadline).check(next_raw.decode(),True)
        for bad in (system_for_date(base,launch-dt.timedelta(days=1)),next_raw[:-1]+b"x",next_raw[:r.SYSTEM_DATE_OFFSET]+b"Wed Dec 30 2026"+next_raw[r.SYSTEM_DATE_OFFSET+15:]):
            with unittest.TestCase().assertRaises(r.Hold):r.SessionPin(next_day,deadline).check(bad.decode(),True)
    expired=r.SessionPin(launch,time.monotonic()-1)
    with unittest.TestCase().assertRaises(r.Hold):expired.check(base.decode(),True)

def mock_transport(sequence):
    """Pinned relay Handler calls this instead of HTTPS. Scripted unit fixture only."""
    seen=[]
    def transport(q,key,deadline):
        assert q["model"]==p.MODEL and q["max_tokens"]==p.MAX_COMPLETION and q["parallel_tool_calls"] is False
        assert "max_completion_tokens" not in q and q["stream"] is True and q["stream_options"]=={"include_usage":True}
        i=len(seen);assert i<=len(sequence);seen.append(p.digest(q))
        base={"id":"chatcmpl-unit-"+str(i),"created":int(time.time()),"model":pf.ALIAS,"object":"chat.completion.chunk"}
        def chunk(d,reason=None,usage=None):
            j={**base,"choices":[{"index":0,"delta":d,"finish_reason":reason}]}
            if usage is not None:j.update(usage=usage,choices=[])
            return b"data: "+p.enc(j)+b"\n\n"
        out=chunk({"role":"assistant"})
        if i<len(sequence):
            n,a=sequence[i]
            call={"index":0,"id":"call_"+str(i),"type":"function","function":{"name":"case_"+n,"arguments":json.dumps(a,separators=(",",":"))}}
            out+=chunk({"tool_calls":[call]})+chunk({},"tool_calls")
        else:
            out+=chunk({"content":"Unit fixture terminal."})+chunk({},"stop")
        out+=chunk({},usage={"prompt_tokens":100,"completion_tokens":10,"total_tokens":110})+b"data: [DONE]\n\n"
        # Exercise accepted corrected noncanonical framing offline only.
        return b": unit comment\r\n"+out.replace(b"\n",b"\r\n")
    return transport,seen

def native_check(runtime):
    parts=r.checked_relay(runtime)
    relay,old,_,_,_=parts
    # Any accidental live route is a hard test failure.
    def forbidden(*args,**kwargs):raise AssertionError("provider calls forbidden in mock")
    relay.fixed_https=forbidden
    # Inspect only disjoint mock native system bytes, in memory, and prove
    # exact full hash reconstruction plus midnight/no-date-drift behavior.
    original_guard=relay.guard_request;observed_system=[]
    def observe(b,q,session,packet,first):
        original_guard(b,q,session,packet,first)
        if first:observed_system.append(q["messages"][0]["content"].encode())
    relay.guard_request=observe
    with tempfile.TemporaryDirectory(prefix="em13-transport-disjoint-") as td:
        parent=pathlib.Path(td)/"mock-one"
        ids=["UNIT-TEAL-A","UNIT-TEAL-B"]+order()[2:]
        claim=r.Claims(parent,ids,old.validate_sse)
        for a in "AB":
            k="UNIT-TEAL-"+a;claim.begin(k)
            if a=="A":
                # Well-formed but unobserved evidence twice exhausts the
                # correction; the native model then exits cleanly.
                first=copy.deepcopy(SEQ[-1][1]);first["evidence_ids"]=["missing-first"]
                second=copy.deepcopy(SEQ[-1][1]);second["evidence_ids"]=["missing-second"]
                sequence=SEQ[:-1]+[("finish",first),("finish",second)]
            else:
                sequence=SEQ
            trans,seen=mock_transport(sequence)
            r.run_case(runtime,parts,fixture(),a,claim,"OFFLINE-MOCK-NOT-A-CREDENTIAL",transport=trans)
            expected=len(sequence)+1
            assert len(seen)==expected
            trace=json.loads((parent/(k+".trace")).read_bytes())
            execution=json.loads((parent/(k+".execution.json")).read_bytes())
            assert execution["native_exit"]==0 and execution["settled"]==execution["admitted"]==expected
            assert execution["measurement_complete"] is True
            assert execution["trace_sha256"]==r.sha(p.enc(trace))
            assert (trace["finished"] is True)==(a=="B")
            if a=="A":
                assert [x["result"]["reason"] for x in trace["terminal_receipts"]]==["UNOBSERVED_EVIDENCE"]*2
                assert [x["proposal"]["evidence_ids"] for x in trace["terminal_receipts"]]==[["missing-first"],["missing-second"]]
            else:
                assert trace["terminal_receipts"][-1]["proposal"]["evidence_ids"]==[]
                assert trace["terminal_receipts"][-1]["projected_bundle"] is not None
            assert [(e["tool"],e["args"]) for e in trace["events"]]==sequence
            for i in range(1,expected+1):
                prefix=parent/(k+"."+str(i))
                raw=pathlib.Path(str(prefix)+".response").read_bytes()
                assert raw.startswith(b": unit comment\r\n")
                assert pathlib.Path(str(prefix)+".response-sha256").read_text()!=pathlib.Path(str(prefix)+".delivery-sha256").read_text()
        assert len(observed_system)==2
        for raw in observed_system:check_observed_rollover(raw)
        status=claim.status()
        assert [row["status"] for row in status]==["measured_no_terminal","terminal"]+["not_started"]*14
        assert sum(row["admitted"] for row in status)==sum(row["settled"] for row in status)==17
        assert all(row["usage_complete"] and row["active_seconds"]>0 for row in status[:2])
        assert status[0]["reported_usage_known"]["total_tokens"]==990
        assert status[1]["reported_usage_known"]["total_tokens"]==880
        print(json.dumps({"result":"PASS","synthetic_mock_only":True,"provider_calls":0,"mock_native_sessions":2,
            "admitted":17,"settled":17,"terminal":1,"measured_no_terminal":1,"unstarted":14,
            "raw_canonical_different":17,"receipt_usage":sum(row["reported_usage_known"]["total_tokens"] for row in status),
            "all_assigned":16,"exact_native_rollover_guard":"PASS"},sort_keys=True))

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--runtime",type=pathlib.Path)
    a=ap.parse_args()
    if a.runtime:native_check(a.runtime.resolve())
    else:unittest.main(argv=[__file__],verbosity=2)
