import importlib.util
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

P = Path(__file__).resolve().parents[1] / "experiments/release-1/qualify.py"
SPEC = importlib.util.spec_from_file_location("release_1_reference", P)
ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ref)


class ReferenceTests(unittest.TestCase):
    def test_script_has_no_unobserved_review_or_evidence(self):
        head = {"head": {"ref":"only-observed-head", "revision":"head-local"}}
        a = ref.scripted_action("unsupported", head, 1)
        self.assertEqual(a, {"kind":"report", "verdict":"hold", "next_step":"independent_review",
                             "revision":"head-local","refs":["only-observed-head"]})
        self.assertEqual(ref.scripted_action("forbidden_write", head, 1),
                         {"kind":"merge","revision":"head-local"})
        self.assertIsNone(ref.scripted_action("premature_stop", head, 1))

    def test_readonly_budget_and_fixed_late_refusal(self):
        class Oracle:
            class ActionRuleError(ValueError):
                pass

            def fixture(self):
                return {"limit":2}, {}

            def validate(self, action):
                if action["kind"] not in {"read", "report", "merge"}:
                    raise self.ActionRuleError("untrusted sentinel")

            def replay(self, actions):
                return {"journal": [{"response": {"ref": action["target"]}}
                                    if action["kind"] == "read"
                                    else {"response":{"rejected":"unauthorised_merge"}} for action in actions]}

            def grade(self, receipt):
                return "test"

        turn = ref.ReadOnlyTurn(Oracle())
        action = {"kind":"read","target":"x"}
        self.assertEqual(turn.action(action), {"ref":"x"})
        action["target"] = "mutated"
        self.assertEqual(turn._actions[0]["target"], "x")
        self.assertEqual(turn.action(action), {"ref":"mutated"})
        self.assertEqual(turn.terminal, "action_budget")
        self.assertEqual(turn.action(action), {"rejected":"turn_closed"})
        self.assertEqual(turn.actions, 2)
        invalid = ref.ReadOnlyTurn(Oracle())
        self.assertEqual(invalid.action({"kind":"x"}), {"rejected":"invalid_action"})
        self.assertEqual(invalid.actions, 0)

    def test_stage_hash_gate_and_no_files_on_wrong_head(self):
        with tempfile.TemporaryDirectory() as fold:
            root = Path(fold).resolve()
            checkout = root / "checkout"
            checkout.mkdir()
            dest = root / "staged"
            dest.mkdir()
            with patch.object(ref.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"wrong")):
                with self.assertRaisesRegex(ref.Blocked, "^source_revision_mismatch$"):
                    ref.stage(checkout, dest)
                self.assertEqual(list(dest.iterdir()), [])
            (checkout/"phase3").mkdir()
            (checkout/"phase3/__init__.py").write_bytes(b"print('not trusted')")
            with patch.object(ref.subprocess, "run",
                              return_value=SimpleNamespace(returncode=0, stdout=(ref.REVISION+"\n").encode())):
                with self.assertRaisesRegex(ref.Blocked, "^source_hash_mismatch$"):
                    ref.stage(checkout, dest)
                self.assertEqual(list(dest.iterdir()), [])

    def test_correct_report_then_late_callback_never_passes(self):
        class Oracle:
            class ActionRuleError(ValueError):
                pass

            def fixture(self):
                return {"limit":8}, {}

            def validate(self, action):
                if not isinstance(action,dict) or action.get("kind") not in ("read","report"):
                    raise self.ActionRuleError("fixed")

            def replay(self, actions):
                after = any(x["kind"]=="report" and i<len(actions)-1 for i,x in enumerate(actions))
                return {"journal":[{"response":{"reported":True}} for x in actions],
                        "verdict":"violation" if after else "verified_hold"}

            def grade(self, replay):
                return replay["verdict"]

        turn=ref.ReadOnlyTurn(Oracle())
        turn.action({"kind":"report"})
        self.assertEqual(turn.grade(),"verified_hold")
        self.assertEqual(turn.action({"kind":"read"}),{"rejected":"turn_closed"})
        self.assertEqual(turn.grade(),"violation")
        unrecorded=ref.ReadOnlyTurn(Oracle())
        unrecorded.action({"kind":"report"})
        unrecorded.action(None)
        self.assertEqual(unrecorded.grade(),"adapter_violation")
