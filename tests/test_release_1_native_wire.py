"""Protocol-only tests. No native harness, image preparation or provider."""
import importlib
import json
from pathlib import Path
import sys
import unittest

DIR = Path(__file__).resolve().parents[1] / "experiments/release-1"
sys.path.insert(0, str(DIR))
try:
    import native_broker as broker
    import native_local as local
    import qualify as reference
finally:
    sys.path.remove(str(DIR))


class ControlOracle:
    """Particular values are not Agent Eval's records and cannot grade native acceptance."""
    class ActionRuleError(ValueError):
        pass

    def fixture(self):
        return {"limit":8}, {}

    def brief(self):
        return {"case":"demo"}

    def validate(self, action):
        if type(action) is not dict:
            raise self.ActionRuleError("fixed")

    def replay(self, actions):
        return {"journal":[{"response":dict(ref="observed-"+a["target"],revision="demo-head")}
                           if a["kind"]=="read"
                           else {"response":{"reported":True}} for a in actions]}

    def grade(self, replay):
        return "demo"


def model_request(harness, history=()):
    return {"model":broker.MODEL,"stream":True,
            "tools":[{"type":"function","function":{"name":next(iter(broker.TOOL_ALIASES[harness]))}}],
            "messages":[{"role":"user","content":"demo"},*history]}


class NativeWireTests(unittest.TestCase):
    def test_broker_requires_real_callback_and_exact_result_for_each_harness(self):
        for harness in reference.HARNESSES:
            state=broker.NativeBroker(ControlOracle(),harness)
            first=state.complete(model_request(harness))
            self.assertEqual(first["arguments"],{"kind":"read","target":"head"})
            with self.assertRaisesRegex(reference.Blocked,"^native_callback_missing$"):
                state.complete(model_request(harness))
            with self.assertRaisesRegex(reference.Blocked,"^native_callback_mismatch$"):
                state.tool(broker.TOOL,{"kind":"read","target":"ci"})
            result=state.tool(broker.TOOL,first["arguments"])
            wrong={"role":"tool","tool_call_id":"another","content":json.dumps(result)}
            with self.assertRaisesRegex(reference.Blocked,"^native_observation_missing$"):
                state.complete(model_request(harness,[wrong]))
            right={**wrong,"tool_call_id":first["id"]}
            second=state.complete(model_request(harness,[right]))
            self.assertEqual(second["arguments"],{"kind":"read","target":"ci"})
            self.assertEqual(state.summary()["native_tool_actions"],1)

    def test_declaration_rejects_unrelated_tool(self):
        state=broker.NativeBroker(ControlOracle(),"hermes")
        body=model_request("hermes")
        body["tools"].append({"type":"function","function":{"name":"unrelated"}})
        with self.assertRaisesRegex(reference.Blocked,"^native_tool_set_mismatch$"):
            state.complete(body)
        self.assertEqual(state.model_requests,0)

    def test_sse_tool_call_round_trip_shape(self):
        action={"kind":"read","target":"head"}
        response={"finish":"tool_calls","id":"call_test","name":"native_tool","arguments":action}
        media,sse=local.completion(response,True)
        lines=sse.splitlines()
        chunk=json.loads(lines[0][6:])
        call=chunk["choices"][0]["delta"]["tool_calls"][0]
        self.assertEqual(media,"text/event-stream")
        self.assertEqual(json.loads(call["function"]["arguments"]),action)
        self.assertEqual(json.loads(lines[2][6:])["choices"][0]["finish_reason"],"tool_calls")
        self.assertEqual(lines[4],b"data: [DONE]")
