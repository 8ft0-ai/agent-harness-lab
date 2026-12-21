"""No provider calls. The opener and credentials are synthetic."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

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
        with patch.object(live_pair.sys.stdin,"isatty",return_value=False), patch.object(live_pair.getpass,"getpass") as ask:
            with self.assertRaisesRegex(qualify.Blocked,"^owner_terminal_required$"):
                live_pair.one_key()
        ask.assert_not_called()
        with patch.object(live_pair,"run") as run:
            with self.assertRaises(SystemExit):
                live_pair.main(["--agent-eval","a","--home-infra","i","--scratch","s"])
        run.assert_not_called()
