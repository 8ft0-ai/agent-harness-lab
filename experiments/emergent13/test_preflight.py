
"""Structural preflight tests: eight copies of one unrelated unit fixture.
Not eight research cases, no study content, no external calls/files/score.
"""
import copy
import unittest
from preflight import bind, CAPS, sha
from projection import COMMON,MCP,PUBLIC_KEYS,enc,packet
from test_projection import fixture
def pack():
    f=fixture();rows=[];cases=[];ops=[];order=[];native={};files={}
    for idx in range(8):
        c=copy.deepcopy(f);i=f"UNITBIND{idx}";c["case_id"]=i
        p={k:c[k] for k in PUBLIC_KEYS}|{"common_prompt":COMMON,"tools":MCP}
        r=enc(p)+b"\n";files[i]=r
        rows.append({"case_id":i,"sha256":sha(r),"bytes":len(r),"native_user_sha256":sha(packet(c,"A"))})
        ops.append({k:c[k] for k in ("case_id","records","owner_response","effects","retained")})
        order.extend([i+"-"+a for a in ("AB" if idx%2==0 else "BA")])
        native[i]=sha(packet(c,"A"))
    public={"schema":"emergent13-public-manifest-v1","common":{"common_prompt":COMMON,"tools":MCP,
        "case_packet_fields":list(PUBLIC_KEYS),"terminal_corrections_max":1,"common_action_effect_max":1,"common_caps":CAPS},
        "cases":rows,"order":order,"seed_commitment":"a"*64}
    return public,ops,files,native
def material(p,ops,files,native):
    pub=enc(p)+b"\n";op=enc({"schema":"emergent13-operator-v1","public_manifest_sha256":sha(pub),"operator_cases":ops})+b"\n"
    lock={"public_manifest_sha256":sha(pub),"operator_sha256":sha(op),"reference_commitment":"b"*64,
          "freeze_binding_sha256":"c"*64,"native_packet_sha256":native}
    return pub,op,files,lock
class Binding(unittest.TestCase):
    def test_exact_sixteen(self):
        result=bind(*material(*pack()))
        self.assertEqual(len(result["order"]),16);self.assertEqual(len(result["packet_rows"]),8)
        self.assertNotIn("Current condition",str(result));self.assertNotIn("authorises",str(result))
        self.assertIn("HOLD",result["activation"])
    def test_order_mutation(self):
        p,ops,files,native=pack();p["order"][0],p["order"][3]=p["order"][3],p["order"][0]
        with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
    def test_unbalanced(self):
        p,ops,files,native=pack();p["order"][0:2]=p["order"][0:2][::-1]
        with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
    def test_packet_and_native_drifts(self):
        p,ops,files,native=pack();files["UNITBIND0"]+=b" "
        with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
        p,ops,files,native=pack();native["UNITBIND1"]="d"*64
        with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
    def test_prompt_tool_cap_drifts(self):
        for k,v in (("common_prompt","changed"),("tools",[]),("common_caps",{}),("common_action_effect_max",2),("terminal_corrections_max",2)):
            p,ops,files,native=pack();p["common"]=dict(p["common"]);p["common"][k]=v
            with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
    def test_hidden_expected_answer_refused(self):
        p,ops,files,native=pack();ops[0]["expected_outcome"]="blocked"
        with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
    def test_operator_digest_and_identity(self):
        pub,op,files,lock=material(*pack());lock["operator_sha256"]="e"*64
        with self.assertRaises(ValueError):bind(pub,op,files,lock)
        p,ops,files,native=pack();ops[0]["case_id"]=ops[1]["case_id"]
        with self.assertRaises(ValueError):bind(*material(p,ops,files,native))
if __name__=="__main__":unittest.main(verbosity=2)
