// Run inside the pinned Pi container with --network none. No real credentials.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {mkdtempSync,readFileSync,rmSync,writeFileSync,existsSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {plan} from "./continuation.mjs";

const home=mkdtempSync(join(tmpdir(),"hosted-fixture-"));
const mock=join(home,"mock.mjs"), sha="1".repeat(40);
try {
  writeFileSync(mock,`
    let calls=0;
    globalThis.fetch=async(url,init)=>{
      if(String(url)!=="https://integrate.api.nvidia.com/v1/chat/completions" ||
        new Headers(init.headers).get("authorization")!=="Bearer synthetic-only" ||
        process.env.PILOT_NVIDIA_KEY) throw Error("unexpected request");
      const model=JSON.parse(init.body).model;
      const chunk=(choices,usage)=>"data: "+JSON.stringify({id:"fixture-"+(++calls),
        object:"chat.completion.chunk",created:1,model,choices,usage})+"\\n\\n";
      const usage={prompt_tokens:128,completion_tokens:20,total_tokens:148,
        prompt_tokens_details:{cached_tokens:64}};
      const data=chunk([{index:0,delta:{role:"assistant",content:"synthetic-answer"},finish_reason:"stop"}],usage);
      const changed=process.env.CHANGE?data.replace('"cached_tokens":64','"cached_tokens":63'):"";
      return new Response(data+changed+"data: [DONE]\\n\\n",{headers:{"content-type":"text/event-stream"}});
    };
  `);
  function check(name,extra,expected){
    const root=join(home,name);
    const env={HOME:home,PATH:"/usr/bin:/bin",GITHUB_SHA:sha,GITHUB_REF:"refs/heads/main",
      GITHUB_RUN_ATTEMPT:"1",PILOT_APPROVAL:"free-4-24-"+sha,PILOT_NVIDIA_KEY:"synthetic-only",...extra};
    const run=spawnSync(process.execPath,["--import",mock,"driver.mjs","--continue",root],
      {cwd:import.meta.dirname,env,encoding:"utf8",timeout:90000});
    assert.ifError(run.error);
    assert.ok(!(run.stdout+run.stderr).includes("synthetic-only"));
    assert.equal(run.status,expected,run.stdout+run.stderr);
    if(expected===1){assert.ok(!existsSync(root));return;}
    const report=spawnSync(process.execPath,["hosted-report.mjs",root],
      {cwd:import.meta.dirname,encoding:"utf8",env:{HOME:home}});
    assert.equal(report.status,expected,report.stderr);
    assert.ok(!report.stdout.includes("synthetic-answer"));
    const result=JSON.parse(report.stdout);
    assert.equal(result.requests,expected===0?21:1);
    assert.equal(result.complete,expected===0?21:0);
    assert.equal(result.unrun,expected===0?0:20);
    for(const arm of "ABC")assert.ok(!existsSync(join(root,"inventory-1-"+arm)));
    const first=join(root,plan().cells[0].join("-"),"journal.jsonl");
    if(expected===2)assert.match(readFileSync(first,"utf8"),/usage_changed/);
  }
  check("repeat",{GITHUB_RUN_ATTEMPT:"2"},1);
  check("branch",{GITHUB_REF:"refs/heads/other"},1);
  check("approval",{PILOT_APPROVAL:""},1);
  check("missing",{PILOT_NVIDIA_KEY:""},1);
  check("conflict",{CHANGE:"yes"},2);
  check("cached",{},0);
  console.log("Hosted synthetic checks passed");
} finally {rmSync(home,{recursive:true,force:true});}
