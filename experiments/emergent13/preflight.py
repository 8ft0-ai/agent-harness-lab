"""Read-only packet/assignment preflight for #13; NEVER activates a campaign.

No provider imports, key prompts, credentials, output writes or hidden scorer
reads. The case custodian must explicitly supply the frozen public/operator
packages and independent commitments. Only exact digests and identities leave
this preflight. Disjoint unit tests exercise the binder in memory.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
from projection import (
    Broker, COMMON, MCP, PUBLIC_KEYS, MODEL, configure, digest, enc, packet,
    CASE_LIMIT, TOTAL_LIMIT, WALL_SECONDS, IDLE_SECONDS, MAX_COMPLETION, CONTEXT,
    MAX_CASE_TOKENS, BIN_SHA, SHIM_SHA, BWRAP_SHA,
)

WIRE_SHA="bc470b7c861eff8713a36f6f221ec1c6411510300cbc62c027ff31f2fc0bf0a6"
CONFIG_SHA="ba55440a5dd1a3629c051aad3de25b2be030e35f6ebcfa83ec2172bbac67d270"
ROUTE="https://integrate.api.nvidia.com/v1/chat/completions"
ALIAS="private/nvidia/nemotron-3.5-super-120b-a12b"
# Accepted #42 implementation and spent receipts; read hash only, never old cases.
RUNTIME_PINS={
    "bin/opencode":BIN_SHA,"shim.py":SHIM_SHA,
    "campaign-relay-sse-live-v1.py":"81fc50fb3c9513cd7cae7aca25569b702433f1efa7f21a006a148e3619c2fbf0",
    "campaign-relay-sse-offline-v1.py":"19abeb2ac3c87dfa9cc9283c92b5c22b4af9fcf78b2ce21af323c59917a01e0b",
    "campaign-live-one/campaign-status.json":"5f27b9b0831ca173928bbabe6007b062295f8d1ac2e220c7435ed88c914f1bee",
    "campaign-serial-v1-one/campaign-status.json":"8caca5e6b76b91d2498779f0d312b2c67ca79f6bd20d433c25ec1382a11d60ea",
    "campaign-serial-v2-one/campaign-status.json":"8876ce32977332c24971a1d181354809efad7f955836f61100cb39cbcfdecee0",
    "relay-canary-sse-serial12-v2-one/result.json":"bddd2ab7363f7c45dd72dbfbedc4b5912cc32fbc8892a652ace5394b767a9b7f",
}
CAPS={"wall_seconds_case":WALL_SECONDS,"no_progress_seconds":IDLE_SECONDS,
      "provider_admissions_case":CASE_LIMIT,"provider_admissions_campaign":TOTAL_LIMIT,
      "max_completion_tokens":MAX_COMPLETION,"context_tokens":CONTEXT,
      "max_reported_tokens_case":MAX_CASE_TOKENS,"parallel":False,"retry":False,"paid_fallback":False}
HEX=re.compile(r"^[0-9a-f]{64}$")
CID=re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,"duplicate JSON key");result[k]=v
    return result
def parse(raw):
    x=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("JSON constant")))
    require(raw==enc(x)+b"\n","not canonical UTF-8 JSON newline")
    return x
def check_hex(x):return isinstance(x,str) and HEX.fullmatch(x) is not None

def bind(public_raw,operator_raw,packet_bytes,lock):
    """Validate data in memory. All expected hashes come from independent custodian.
    packet_bytes supplies only named public files; no path to hidden truth exists."""
    required={"public_manifest_sha256","operator_sha256","reference_commitment","freeze_binding_sha256","native_packet_sha256"}
    require(set(lock)==required,"lock fields")
    for k in required-{"native_packet_sha256"}:require(check_hex(lock[k]),"lock digest")
    require(sha(public_raw)==lock["public_manifest_sha256"],"public manifest drift")
    require(sha(operator_raw)==lock["operator_sha256"],"operator package drift")
    pub=parse(public_raw);op=parse(operator_raw)
    require(set(pub)=={"schema","common","cases","order","seed_commitment"} and pub["schema"]=="emergent13-public-manifest-v1","public wrapper")
    require(set(op)=={"schema","public_manifest_sha256","operator_cases"} and op["schema"]=="emergent13-operator-v1" and op["public_manifest_sha256"]==sha(public_raw),"operator cross binding")
    require(pub["common"]["common_prompt"]==COMMON and pub["common"]["tools"]==MCP,"common prompt/tool drift")
    require(pub["common"]["terminal_corrections_max"]==1 and pub["common"]["common_action_effect_max"]==1 and pub["common"]["common_caps"]==CAPS,"correction/cap drift")
    require(pub["common"]["case_packet_fields"]==list(PUBLIC_KEYS),"public case field drift")
    require(len(pub["cases"])==8 and len(op["operator_cases"])==8,"fixed case count")
    ids=[r["case_id"] for r in pub["cases"]]
    require(all(CID.fullmatch(i) for i in ids) and len(set(ids))==8,"case identities")
    require(set(packet_bytes)==set(ids) and set(lock["native_packet_sha256"])==set(ids),"packet set")
    operator={}
    for row in op["operator_cases"]:
        require(set(row)=={"case_id","records","owner_response","effects","retained"},"unexpected operator field")
        i=row["case_id"];require(i in ids and i not in operator,"operator identity")
        operator[i]=row
    order=pub["order"];require(type(order) is list and len(order)==16 and len(set(order))==16,"assignment count")
    seen=[];ab=0
    for i in range(0,16,2):
        l,r=order[i:i+2];c=l[:-2];a=l[-1:];b=r[-1:]
        require(c in ids and c==r[:-2] and set((a,b))=={"A","B"} and l[-2:-1]==r[-2:-1]=="-","matched pair order")
        require(c not in seen,"duplicate pair");seen.append(c);ab+=a=="A"
    require(set(seen)==set(ids) and ab==4,"order balance")
    rows=[]
    for row in pub["cases"]:
        c=row["case_id"];raw=packet_bytes[c]
        require(set(row)=={"case_id","sha256","bytes","native_user_sha256"} and row["bytes"]==len(raw) and row["sha256"]==sha(raw),"packet byte drift")
        p=parse(raw)
        require(set(p)==set(PUBLIC_KEYS)|{"common_prompt","tools"} and p["case_id"]==c,"public packet schema")
        require(p["common_prompt"]==COMMON and p["tools"]==MCP,"packet common metadata drift")
        # Join only public packet fields with exact operator synthetic-world fixture.
        case={k:p[k] for k in PUBLIC_KEYS}|operator[c]
        a=Broker(case,"A");b=Broker(case,"B")
        native=packet(case,"A");require(native==packet(case,"B"),"arm packet drift")
        require(check_hex(lock["native_packet_sha256"][c]) and sha(native)==lock["native_packet_sha256"][c]==row["native_user_sha256"],"native user packet drift")
        # No tool execution, no case scoring: deterministic equality of initial state and packets.
        require(a.ledger==b.ledger=={} and a.events==b.events==[],"initial state drift")
        rows.append({"case_id":c,"packet_file_sha256":sha(raw),"native_user_sha256":sha(native)})
    require(digest(configure())==CONFIG_SHA,"native config drift")
    return {"schema":"emergent13-offline-binding-v1","public_manifest_sha256":sha(public_raw),
            "operator_sha256":sha(operator_raw),"reference_commitment":lock["reference_commitment"],
            "freeze_binding_sha256":lock["freeze_binding_sha256"],"order":order,"packet_rows":rows,
            "mcp_sha256":digest(MCP),"config_sha256":CONFIG_SHA,"native_wire_tool_sha256":WIRE_SHA,
            "native_common_prompt_sha256":sha(COMMON.encode()),"caps":CAPS,"request_model":MODEL,
            "response_alias":ALIAS,"route":ROUTE,"parallel_tool_calls":False,"fallback":False,"retry":False,
            "translation":{"max_completion_tokens_to_max_tokens":MAX_COMPLETION},
            "utc_remaining_required_seconds":16*WALL_SECONDS+900,
            "billing":"owner-confirmed free route required; alias/billing independently unverified",
            "live_route_qualification":"#42 serial12 12/12; noncanonical SSE offline only",
            "activation":"HOLD; no provider calls, no activation path"}

def runtime_check(runtime,parent):
    require(parent.absolute()==runtime.absolute()/"emergent13-campaign-one","unexpected output parent")
    require(not parent.exists() and not parent.is_symlink(),"fresh output parent not absent")
    require(sha(pathlib.Path("/usr/bin/bwrap").read_bytes())==BWRAP_SHA,"bwrap drift")
    for name,wanted in RUNTIME_PINS.items():
        require(sha((runtime/name).read_bytes())==wanted,"prior runtime/spent receipt drift")
    return {"runtime_pins":RUNTIME_PINS,"bwrap":BWRAP_SHA,"prior_claims":"verified spent receipts unchanged",
            "fresh_parent_name":parent.name,"fresh_parent_absent":True}

def checked_file(path):
    require(not path.is_symlink() and path.is_file(),"expected regular explicit file")
    return path.read_bytes()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("public-manifest","operator-package","packet-dir","lock","runtime","fresh-parent"):
        ap.add_argument("--"+k,required=True,type=pathlib.Path)
    a=ap.parse_args()
    lock=parse(checked_file(a.lock))
    public=checked_file(a.public_manifest);operator=checked_file(a.operator_package)
    require(sha(public)==lock["public_manifest_sha256"],"public manifest drift")
    meta=parse(public)
    ids=[r["case_id"] for r in meta["cases"]];require(all(CID.fullmatch(i) for i in ids),"unsafe packet file ID")
    packets={i:checked_file(a.packet_dir/(i+".json")) for i in ids}
    result=bind(public,operator,packets,lock)
    result.update(runtime_check(a.runtime,a.fresh_parent))
    result["source_sha256"]={n:sha((pathlib.Path(__file__).parent/n).read_bytes()) for n in ("projection.py","preflight.py","native_mock_check.py")}
    result["native_system_date"]=dt.datetime.now(dt.timezone.utc).strftime("%a %b %d %Y")
    # This binds case packets/fixture/schema/caps and spent receipts, not the
    # complete live controller or date-dependent native system suffix/activation.
    result["native_system_exact_guard"]={"qualified_mock_utc_date":"Mon Dec 28 2026",
        "qualified_mock_system_sha256":"39c8ed59b73ee7ee1ae3ae12936ad213dce1dfe415c7df2b4324cdf78971b1a7",
        "qualified_mock_suffix_sha256":"330eb9261eadeb174479306d8d24e8ac352b2711976583bacead19e6ffa88cce",
        "date_matches":result["native_system_date"]=="Mon Dec 28 2026",
        "status":"pending exact date-bound live controller acceptance"}
    print("OFFLINE_BINDING "+enc(result).decode())
    print("OFFLINE_BINDING_SHA256 "+digest(result))
if __name__=="__main__":main()
