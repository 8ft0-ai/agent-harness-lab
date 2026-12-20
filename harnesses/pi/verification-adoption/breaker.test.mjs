import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {mkdtempSync,writeFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {BREAKERS,repetitionGuard} from "./breakers.mjs";
import {usageMatches} from "./continuation.mjs";

const repeated=repetitionGuard();
assert.deepEqual([1,2,3,4].map(i=>repeated("read",{path:i===4?"new":"task.json"})),[false,false,true,false]);
assert.equal(BREAKERS.requests,30);
assert.equal(BREAKERS.requestTimeoutMs,300000);
assert.equal(BREAKERS.elapsedMs,1800000);
for(const output of [4097,32768,32769]){
  const w={prompt_tokens:12,completion_tokens:output,total_tokens:12+output};
  const p={input:12,output,totalTokens:12+output,cacheRead:0,cacheWrite:0};
  assert.equal(usageMatches(w,p,32768),output<=32768);
  assert.equal(usageMatches(w,p),false);
}
const home=mkdtempSync(join(tmpdir(),"breaker-test-")), mock=join(home,"mock.mjs");
try{
  writeFileSync(mock,`
    let n=0;
    globalThis.fetch=async(url,init)=>{
      const {max_tokens,model}=JSON.parse(init.body);
      if(max_tokens!==32768||process.env.PILOT_NVIDIA_KEY)throw Error("limit or secret");
      if(process.env.QUOTA)return new Response("{}",{status:429});
      const output=++n===1?32768:5000;
      const chunk={id:"fixture-"+n,object:"chat.completion.chunk",created:1,model,
        choices:[{index:0,delta:{role:"assistant",content:"private-fixture"},finish_reason:n===1?"length":"stop"}],
        usage:{prompt_tokens:12,completion_tokens:output,total_tokens:12+output}};
      return new Response("data: "+JSON.stringify(chunk)+"\\n\\ndata: [DONE]\\n\\n",{headers:{"content-type":"text/event-stream"}});
    };
  `);
  for(const quota of [false,true]){
    const root=join(home,String(quota)),sha="1".repeat(40);
    const env={HOME:home,PATH:"/usr/bin:/bin",GITHUB_SHA:sha,GITHUB_REF:"refs/heads/main",
      GITHUB_RUN_ATTEMPT:"1",PILOT_APPROVAL:"free-breakers-v1-"+sha,PILOT_NVIDIA_KEY:"synthetic-only",
      ...(quota?{QUOTA:"1"}:{})};
    const run=spawnSync(process.execPath,["--import",mock,"driver.mjs","--breakers",root],
      {cwd:import.meta.dirname,env,encoding:"utf8",timeout:90000});
    assert.equal(run.status,quota?2:0,run.stdout+run.stderr);
    const report=spawnSync(process.execPath,["breaker-report.mjs",root],
      {cwd:import.meta.dirname,env:{HOME:home},encoding:"utf8"});
    assert.equal(report.status,quota?2:0,report.stderr);
    const rows=JSON.parse(report.stdout);
    assert.equal(rows.length,24);
    assert.ok(rows.every(row=>row.length===18&&row.every(Number.isSafeInteger)));
    assert.deepEqual(rows[0].slice(0,5),quota?[1,2,0,8,1]:[1,1,0,1,1]);
    assert.equal(rows[1][1],quota?4:0);
    assert.equal(rows[1][11],quota?0:5000);
  }
  console.log("Breaker mock, high output, quota stop and numeric receipts passed");
}finally{rmSync(home,{recursive:true,force:true});}
