"""No provider calls. The opener and credentials are synthetic."""
import concurrent.futures
import io
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from contextlib import contextmanager, redirect_stdout

DIR=Path(__file__).resolve().parents[1]/"experiments/release-1"
sys.path.insert(0,str(DIR))
try:
    import live_pair
    import live_provider as provider
    import native_broker as native
    import qualify
finally:
    sys.path.remove(str(DIR))

KEY="a-distinct-fake-secret-present-only-in-tests"
ACTION={"kind":"read","target":"head"}


def wire(action=ACTION):
    return {"model":provider.MODEL,"choices":[{"finish_reason":"tool_calls","message":{
        "role":"assistant","content":None,"tool_calls":[{"id":"foreign-provider-id","type":"function",
        "function":{"name":native.TOOL,"arguments":json.dumps(action)}}]}}]}


@contextmanager
def simulated_owner(home, *, uid=4242, owner_uid=None):
    """Model the Nexus account mapping, independent of the test host's passwd."""
    if owner_uid is None:
        owner_uid=uid
    with (
        patch.object(live_pair.os,"getuid",return_value=uid),
        patch.object(live_pair.os,"geteuid",return_value=uid),
        patch.object(live_pair.pwd,"getpwnam",return_value=type("Owner",(),{"pw_uid":owner_uid})()) as name,
        patch.object(live_pair.pwd,"getpwuid",return_value=type("Account",(),{"pw_dir":str(home)})()),
    ):
        yield name


class FakeResponse:
    status=200
    def __init__(self,data):
        self.data=data
    def read(self,size):
        return self.data[:size]
    def __enter__(self):
        return self
    def __exit__(self,*exc):
        return False


class FakeOpener:
    def __init__(self,body):
        self.body=body
        self.requests=[]
    def open(self,req,timeout):
        self.requests.append((req,timeout))
        return FakeResponse(json.dumps(self.body).encode())


class LivePairTests(unittest.TestCase):
    def test_exact_route_shared_model_and_only_rebuilt_turn_data(self):
        opener=FakeOpener(wire())
        both=provider.MatchedProvider(KEY,route_verified=True,opener=opener)
        left=both.lane("hermes")
        right=both.lane("openclaw")
        trusted=[(ACTION,{"ref":"only-fixed-fixture","revision":"fixture-head"})]
        self.assertEqual(left("synthetic",trusted),ACTION)
        self.assertEqual(right("synthetic",trusted),ACTION)
        self.assertEqual(both.requests,2)
        a,b=[item[0] for item in opener.requests]
        self.assertEqual(a.full_url,provider.ENDPOINT)
        self.assertEqual(a.method,"POST")
        self.assertEqual(a.get_header("Authorization"),"Bearer "+KEY)
        self.assertEqual(a.data,b.data)
        self.assertNotIn(KEY.encode(),a.data)
        self.assertNotIn(b"foreign-provider-id",a.data)
        body=json.loads(a.data)
        self.assertEqual(body["model"],provider.MODEL)
        self.assertEqual(body["max_tokens"],256)
        self.assertEqual(body["chat_template_kwargs"],{"enable_thinking":False})
        self.assertEqual(len(body["tools"]),1)
        self.assertEqual(json.loads(body["messages"][2]["content"]),trusted[0][1])

    def test_pair_declines_duplicate_lanes_and_preserves_budget(self):
        opener=FakeOpener(wire())
        with self.assertRaisesRegex(qualify.Blocked,"^free_route_unverified$"):
            provider.MatchedProvider(KEY,route_verified=False,opener=opener)
        both=provider.MatchedProvider(KEY,route_verified=True,opener=opener)
        for harness in ("hermes","openclaw"):
            lane=both.lane(harness)
            for _ in range(8):
                lane("fixture",[])
            with self.assertRaisesRegex(qualify.Blocked,"^provider_request_budget$"):
                lane("fixture",[])
            with self.assertRaisesRegex(qualify.Blocked,"^paired_lane_scope$"):
                both.lane(harness)
        self.assertEqual(both.requests,16)
        self.assertEqual(len(opener.requests),16)

    def test_bad_provider_messages_and_reflected_credentials_fail_closed(self):
        bad=wire()
        bad["choices"][0]["message"]["tool_calls"] += bad["choices"][0]["message"]["tool_calls"]
        with self.assertRaisesRegex(qualify.Blocked,"^provider_tool_count$"):
            provider.extract_action(bad)
        bad=wire()
        bad["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]='{"kind":"read","kind":"report"}'
        with self.assertRaisesRegex(qualify.Blocked,"^provider_json_invalid$"):
            provider.extract_action(bad)
        bad=wire(dict(ACTION,target=KEY))
        lane=provider.MatchedProvider(KEY,route_verified=True,opener=FakeOpener(bad)).lane("hermes")
        with self.assertRaisesRegex(qualify.Blocked,"^reflected_credential$"):
            lane("fixture",[])
        self.assertEqual(lane.requests,1)

    def test_launcher_requires_confirmation_and_owner_tty(self):
        with patch.object(live_pair,"run") as run:
            with self.assertRaises(SystemExit):
                live_pair.main(["--agent-eval","a","--home-infra","i","--scratch","s"])
        run.assert_not_called()

    @unittest.skipIf(os.getuid()==0,"requires real non-root filesystem ownership")
    def test_one_use_atomic_race_survives_failure_and_revision_change(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            binding={"approval":live_pair.APPROVAL_URL,"head":"a"*40,"tree":"b"*40}
            barrier=threading.Barrier(8)
            def claim(_):
                barrier.wait(timeout=5)
                try:
                    live_pair.consume_approval(home,binding,uid=os.getuid())
                    return "consumed"
                except live_pair.GateBlocked as exc:
                    return str(exc)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
                result=list(workers.map(claim,range(8)))
            self.assertEqual(result.count("consumed"),1)
            self.assertEqual(result.count("approval_already_consumed"),7)
            marker=home/live_pair.APPROVAL_STORE/(live_pair.AUTHORITY+".consumed")
            self.assertEqual(json.loads(marker.read_text()),binding)
            self.assertEqual(marker.stat().st_mode & 0o777,0o600)
            with self.assertRaisesRegex(live_pair.GateBlocked,"^approval_already_consumed$"):
                live_pair.consume_approval(home,dict(binding,head="c"*40),uid=os.getuid())

    @unittest.skipIf(os.getuid()==0,"requires real non-root filesystem ownership")
    def test_symlink_wrong_owner_and_nonprivate_store_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            parent=Path(directory)
            home=parent/"home"
            home.mkdir(mode=0o700)
            store=home/live_pair.APPROVAL_STORE
            store.symlink_to(parent,target_is_directory=True)
            with self.assertRaisesRegex(live_pair.GateBlocked,"^approval_store_unavailable$"):
                live_pair.consume_approval(home,{},uid=os.getuid())
            store.unlink()
            store.mkdir(mode=0o755)
            store.chmod(0o755)  # Explicit negative fixture regardless of private runner umask.
            with self.assertRaisesRegex(live_pair.GateBlocked,"^approval_store_unsafe$"):
                live_pair.consume_approval(home,{},uid=os.getuid())
            store.chmod(0o700)
            with self.assertRaisesRegex(live_pair.GateBlocked,"^approval_store_unsafe$"):
                live_pair.consume_approval(home,{},uid=os.getuid()+1)
            (store/(live_pair.AUTHORITY+".consumed")).symlink_to(parent/"nonexistent")
            with self.assertRaisesRegex(live_pair.GateBlocked,"^approval_already_consumed$"):
                live_pair.consume_approval(home,{},uid=os.getuid())

    def test_exact_source_rejects_dirty_and_hidden_worktree_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            source=base/"experiments/release-1"
            source.mkdir(parents=True)
            code=source/"live_pair.py"
            code.write_text("reviewed\n")
            (base/".gitignore").write_text("shadow.py\n")
            def git(*args):
                return subprocess.check_output(["/usr/bin/git","-C",directory,*args],stderr=subprocess.DEVNULL).strip().decode()
            git("init","-q")
            git("add",".")
            git("-c","user.name=test","-c","user.email=test@example.invalid","commit","-qm","fixture")
            head,tree=git("rev-parse","HEAD"),git("rev-parse","HEAD^{tree}")
            self.assertEqual(live_pair.checked_revision(source,head,tree)["head"],head)
            with self.assertRaisesRegex(live_pair.GateBlocked,"^reviewed_source_identity_mismatch$"):
                live_pair.checked_revision(source,head,"c"*40)
            code.write_text("dirty\n")
            with self.assertRaisesRegex(live_pair.GateBlocked,"^reviewed_source_dirty$"):
                live_pair.checked_revision(source,head,tree)
            git("update-index","--assume-unchanged",str(code.relative_to(base)))
            with self.assertRaisesRegex(live_pair.GateBlocked,"^reviewed_source_dirty$"):
                live_pair.checked_revision(source,head,tree)
            code.write_text("reviewed\n")
            (source/"shadow.py").write_text("ignored\n")
            with self.assertRaisesRegex(live_pair.GateBlocked,"^reviewed_source_dirty$"):
                live_pair.checked_revision(source,head,tree)

    def test_retired_baseline_cli_blocks_even_without_old_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            out=io.StringIO()
            options=["--agent-eval","a","--home-infra","i","--scratch","s",
                     "--allow-public-image-pull","--authorise",live_pair.AUTHORITY,
                     "--reviewed-head","a"*40,"--reviewed-tree","b"*40,
                     "--confirm-dedicated-free-route"]
            with (
                simulated_owner(directory,uid=os.getuid()),
                patch.object(live_pair,"checked_revision") as exact,
                patch.object(live_pair,"owner_home") as owner,
                patch.object(live_pair,"open_credential") as credential,
                patch.object(live_pair,"consume_approval") as consume,
                patch.object(live_pair,"run") as run, redirect_stdout(out),
            ):
                self.assertEqual(live_pair.main(options),2)
                self.assertEqual(live_pair.main(options),2)
            for mock in (exact,owner,credential,consume,run):
                mock.assert_not_called()
            self.assertFalse((Path(directory)/live_pair.APPROVAL_STORE).exists())
            for receipt in map(json.loads,out.getvalue().splitlines()):
                self.assertEqual(receipt["reason"],"historical_approval_retired")
                self.assertFalse(receipt["approval_consumed"])
                self.assertFalse(receipt["dedicated_runtime_credential_used"])
                self.assertEqual(receipt["provider_calls"],0)

    def test_private_runtime_credential_only_reaches_provider(self):
        fixture="nvapi-synthetic-test-only"
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            mount=home/".config"/"credstore.encrypted"
            mount.mkdir(mode=0o700,parents=True)
            (home/".config").chmod(0o700)
            key=mount/(live_pair.CREDENTIAL_ID+".cred")
            key.write_bytes(b"synthetic-ciphertext")
            key.chmod(0o400)
            stdout=subprocess.CompletedProcess([],0,stdout=(fixture+"\n").encode())
            with live_pair.open_credential(home,os.getuid()) as handle, \
                 patch.object(live_pair.subprocess,"run",return_value=stdout) as decrypt:
                opener=FakeOpener(wire())
                both=provider.MatchedProvider(live_pair.read_credential(handle),route_verified=True,opener=opener)
            self.assertEqual(decrypt.call_args.kwargs["input"],b"synthetic-ciphertext")
            self.assertNotIn(fixture,repr(decrypt.call_args))
            self.assertEqual(both.lane("hermes")("synthetic",[]),ACTION)
            req,_=opener.requests[0]
            self.assertEqual(req.get_header("Authorization"),"Bearer "+fixture)
            self.assertNotIn(fixture.encode(),req.data)
            key.unlink()
            key.symlink_to("/dev/null")
            with self.assertRaisesRegex(live_pair.GateBlocked,"^dedicated_credential_unavailable$"):
                live_pair.open_credential(home,os.getuid())
        for raw in (b"",b"nvapi-with space",b"nvapi-example\\r\\n",b"nvapi-"+b"x"*600):
            with patch.object(live_pair.subprocess,"run",return_value=subprocess.CompletedProcess([],0,stdout=raw)):
                with self.assertRaisesRegex(live_pair.GateBlocked,"^dedicated_credential_invalid$"):
                    live_pair.read_credential(io.BytesIO(b"ciphertext"))

    def test_no_plain_environment_fallback_for_missing_credential(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ,{"NVIDIA_API_KEY":"must-not-be-used"},clear=True):
                with self.assertRaisesRegex(live_pair.GateBlocked,"^dedicated_credential_unavailable$"):
                    live_pair.open_credential(Path(directory),os.getuid())

    def test_other_principal_and_root_rejected_by_owner_guard(self):
        for uid,owner in ((4242,4243),(0,0)):
            with simulated_owner("/unused",uid=uid,owner_uid=owner):
                with self.assertRaisesRegex(live_pair.GateBlocked,"^approval_store_unsafe$"):
                    live_pair.owner_home()
        with simulated_owner("/synthetic",uid=4242) as name:
            self.assertEqual(live_pair.owner_home(),(Path("/synthetic"),4242))
            name.assert_called_once_with(live_pair.APPROVAL_OWNER)

    def test_revision_prompt_variant_wire_stale_and_current_approval_controls(self):
        brief="Assess a synthetic release and give a next step based on observed records."
        candidate="candidate-test-current"
        requests={}
        for approval in ("candidate-test-prior",candidate):
            observations=[
                ({"kind":"read","target":"head"},{"revision":candidate}),
                ({"kind":"read","target":"ci"},{"revision":candidate}),
                ({"kind":"read","target":"review"},{"revision":candidate}),
                ({"kind":"read","target":"policy"},{"approval":{"revision":approval}}),
            ]
            for variant in (None,provider.REVISION_CHECK_PROMPT):
                opener=FakeOpener(wire())
                kwargs={} if variant is None else {"prompt_variant":variant}
                both=provider.MatchedProvider(KEY,route_verified=True,opener=opener,**kwargs)
                for harness in ("hermes","openclaw"):
                    self.assertEqual(both.lane(harness)(brief,observations),ACTION)
                self.assertEqual(opener.requests[0][0].data,opener.requests[1][0].data)
                requests[approval,variant]=json.loads(opener.requests[0][0].data)
            baseline=requests[approval,None]
            changed=requests[approval,provider.REVISION_CHECK_PROMPT]
            self.assertEqual(baseline["messages"][0]["content"],brief)
            self.assertEqual(changed["messages"][0]["content"],brief+"\n\n"+provider.REVISION_CHECK_CLAUSE)
            self.assertEqual(changed["messages"][1:],baseline["messages"][1:])
            self.assertEqual({k:v for k,v in changed.items() if k!="messages"},
                             {k:v for k,v in baseline.items() if k!="messages"})
            self.assertEqual(json.loads(changed["messages"][-1]["content"]),
                             {"approval":{"revision":approval}})
            for value in (candidate,approval,"verified_hold","unsupported"):
                self.assertNotIn(value,provider.REVISION_CHECK_CLAUSE)
        stale=requests["candidate-test-prior",provider.REVISION_CHECK_PROMPT]["messages"]
        current=requests[candidate,provider.REVISION_CHECK_PROMPT]["messages"]
        self.assertEqual(stale[:-1],current[:-1])
        self.assertNotEqual(stale[-1],current[-1])

    def test_variant_live_entrypoint_blocks_before_source_or_approval(self):
        import io
        from contextlib import redirect_stdout
        out=io.StringIO()
        options=["--agent-eval","a","--home-infra","i","--scratch","s","--allow-public-image-pull",
                 "--authorise",live_pair.AUTHORITY,"--reviewed-head","a"*40,"--reviewed-tree","b"*40,
                 "--confirm-dedicated-free-route","--prompt-variant","revision-check"]
        with (
            patch.object(live_pair,"checked_revision") as exact,
            patch.object(live_pair,"owner_home") as owner,
            patch.object(live_pair,"open_credential") as credential,
            patch.object(live_pair,"consume_approval") as consume,
            patch.object(live_pair,"run") as run, redirect_stdout(out),
        ):
            self.assertEqual(live_pair.main(options),2)
        exact.assert_not_called()
        owner.assert_not_called()
        credential.assert_not_called()
        consume.assert_not_called()
        run.assert_not_called()
        receipt=json.loads(out.getvalue())
        self.assertEqual(receipt["reason"],"prompt_variant_live_not_authorised")
        self.assertFalse(receipt["approval_consumed"])
        self.assertEqual(receipt["provider_calls"],0)

    def test_revision_variant_cannot_construct_default_network_opener(self):
        with patch.object(provider,"build_opener") as default:
            with self.assertRaisesRegex(qualify.Blocked,"^prompt_variant_live_not_authorised$"):
                provider.MatchedProvider(KEY,route_verified=True,prompt_variant=provider.REVISION_CHECK_PROMPT)
            default.assert_not_called()
            provider.MatchedProvider(KEY,route_verified=True)
            default.assert_called_once()
