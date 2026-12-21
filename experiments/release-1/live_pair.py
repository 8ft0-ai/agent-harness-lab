"""Owner-operated, one matched NVIDIA free-route pair; no dry-run bypass."""
from __future__ import annotations

import argparse
import getpass
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import warnings

# Isolated Python does not search this package directory by default. Bind only
# the immutable reviewed sibling modules, not the caller's work directory.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from live_provider import (
    ENDPOINT, MODEL, MAX_LANE_REQUESTS, MAX_OUTPUT_TOKENS, MAX_PAIR_REQUESTS, MatchedProvider
)
from native_run import HOME_INFRA_REVISION, PREP_PINS, prep_import, qualify_native
from qualify import Blocked, HARNESSES, PINS, REVISION, stage

AUTHORITY = "one-free-matched-release-1-pair"
SCHEMA = "harness-lab-release-1-matched-live-v1"
STOP_PAIR = {
    "provider_rate_limited", "provider_http_rejected", "provider_transport_rejected",
    "provider_model_mismatch", "reflected_credential", "provider_deadline_unavailable",
}


def one_key():
    if not sys.stdin.isatty():
        raise Blocked("owner_terminal_required")
    with warnings.catch_warnings():
        warnings.simplefilter("error",getpass.GetPassWarning)
        try:
            return getpass.getpass("Dedicated free NVIDIA test key (hidden; one pair): ")
        except (getpass.GetPassWarning,EOFError,OSError):
            raise Blocked("hidden_key_input_unavailable") from None


def run(args,receipt):
    provider=None
    with tempfile.TemporaryDirectory(prefix="harness-release-1-live-source-") as folder:
        root=Path(folder)
        try:
            stage(args.agent_eval.resolve(strict=True),root)
            sys.path.insert(0,str(root))
            try:
                if any(name=="phase3" or name.startswith("phase3.") for name in sys.modules):
                    raise Blocked("source_module_already_loaded")
                oracle=importlib.import_module("phase3.release_decision")
                receipt["canonical_controls"]=len(oracle.qualify()["controls"])
            finally:
                sys.path.remove(str(root))
            prep=prep_import(args.home_infra.resolve(strict=True),root)
            scratch=args.scratch.absolute()
            if any(scratch.iterdir()):
                raise Blocked("scratch_parent_not_empty")
            provider=MatchedProvider(one_key(),route_verified=args.confirm_dedicated_free_route)
            receipt["manual_hidden_key_entries"]=1
            for harness in HARNESSES:
                result=qualify_native(prep,oracle,scratch,harness,planner=provider.lane(harness))
                if (result.get("status")=="verified"
                    and result.get("confirmed_action_sequence_sha256")!=result.get("action_sequence_sha256")):
                    result.update(status="blocked",reason="native_confirmed_action_digest_mismatch")
                receipt["native"].append(result)
                if not result.get("scratch_removed") or result.get("reason") in STOP_PAIR:
                    break
        finally:
            receipt["provider_calls"]=provider.requests if provider else 0
    receipt["source_stage_removed"]=not root.exists()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-eval",type=Path,required=True)
    parser.add_argument("--home-infra",type=Path,required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--allow-public-image-pull",action="store_true",required=True)
    parser.add_argument("--authorise",choices=(AUTHORITY,),required=True)
    parser.add_argument("--confirm-dedicated-free-route",action="store_true",required=True)
    args=parser.parse_args(argv)
    receipt={"schema":SCHEMA,"model":MODEL,"endpoint":ENDPOINT,"fallback":False,
             "billing":"not_independently_verified","provider_calls":0,"manual_hidden_key_entries":0,
             "max_provider_calls_per_lane":MAX_LANE_REQUESTS,"max_provider_calls_per_pair":MAX_PAIR_REQUESTS,
             "max_output_tokens_per_call":MAX_OUTPUT_TOKENS,"agent_eval_head":REVISION,"source_sha256":PINS,
             "image_prep_source":{"revision":HOME_INFRA_REVISION,"source_sha256":PREP_PINS},
             "source_stage_removed":False,"native":[]}
    try:
        run(args,receipt)
    except Blocked as exc:
        receipt["reason"]=str(exc)
    except (OSError,ValueError,TypeError,ImportError,KeyError,IndexError,subprocess.SubprocessError):
        receipt["reason"]="paired_launcher_blocked"
    except KeyboardInterrupt:
        receipt["reason"]="owner_cancelled"
    finally:
        verified=(receipt["source_stage_removed"] and "reason" not in receipt
                  and len(receipt["native"])==2
                  and all(lane["status"]=="verified" and lane["provider_calls"]>=1 for lane in receipt["native"]))
        receipt["status"]="verified" if verified else "blocked"
        print(json.dumps(receipt,sort_keys=True))
    return 0 if verified else 2


if __name__=="__main__":
    raise SystemExit(main())
