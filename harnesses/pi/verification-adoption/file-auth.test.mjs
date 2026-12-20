// Synthetic account and cohort only. Run in a network-disabled namespace.
import assert from "node:assert/strict";
import {createHash,randomUUID} from "node:crypto";
import {chmodSync,copyFileSync,existsSync,mkdtempSync,readFileSync,readdirSync,rmSync,symlinkSync,writeFileSync} from "node:fs";
import {join} from "node:path";
import {spawnSync} from "node:child_process";

const root=mkdtempSync(join(import.meta.dirname,".file-auth-"));
try{
 const key="fixture-"+randomUUID(),file=join(root,"fixture"),link=join(root,"link");
 const model="nvidia/nemotron-3.5-lightning-30b-a3b";
 const endpoint="https://integrate.api.nvidia.com/v1/chat/completions";
 const tasks=Array.from({length:8},(_,i)=>({id:"mock"+i,instruction:"Fixture only",data:[]}));
 const order=tasks.flatMap(t=>["A","B","C"].map(a=>[t.id,a]));
 copyFileSync(join(import.meta.dirname,"driver.mjs"),join(root,"driver.mjs"));
copyFileSync(join(import.meta.dirname,"breakers.mjs"),join(root,"breakers.mjs"));
 writeFileSync(join(root,"cohort.json"),JSON.stringify({version:"mock",model,tasks,order}));
 writeFileSync(join(root,"development.json"),"{}");
 writeFileSync(join(root,"grade.mjs"),"");
 const sourceHashes=Object.fromEntries(["driver.mjs","cohort.json","development.json","grade.mjs"]
  .map(n=>[n,createHash("sha256").update(readFileSync(join(root,n))).digest("hex")]));
 const approval={kind:"owner-approved-pi-verification-adoption/v1",sourceHashes,model,endpoint,
  expenditureAUD:0,freeEndpointConfirmed:true,sessions:24,aggregateRequests:144,
  aggregateReservedOutput:589824,aggregateSessionMs:7200000,
  budget:{requests:6,outputPerRequest:4096,outputReserved:24576,requestBytes:32768,tools:12,elapsedMs:300000,requestTimeoutMs:90000}};
 writeFileSync(join(root,"approval.json"),JSON.stringify(approval));
 // No forwarding. A single synthetic refusal must stop the entire run.
 writeFileSync(join(root,"mock.mjs"),`
  import {readFileSync} from "node:fs";
  globalThis.fetch=async(url,init)=>{
   const value=readFileSync("fixture","utf8").trim();
   if(String(url)!==${JSON.stringify(endpoint)}||init.method!=="POST"||
      new Headers(init.headers).get("authorization")!=="Bearer "+value||
      "NVIDIA_API_KEY" in process.env)throw Error("unexpected request");
   console.log("MOCK_AUTH_OK");
   return Response.json({error:{message:"mock refusal"}},{status:429});
  };
 `);
 function run(path,extra={}){
  const env={HOME:root,PATH:"/usr/bin:/bin",...extra};
  if(path)env.NVIDIA_API_KEY_FILE=path;
  const r=spawnSync(process.execPath,["--import","./mock.mjs","driver.mjs","--live","results","approval.json"],
   {cwd:root,env,encoding:"utf8",timeout:30000});
  assert.ifError(r.error);
  assert.ok(!(r.stdout+r.stderr).includes(key),"fixture leaked in output");
  return r;
 }
 let rejected=0;
 function reject(path,extra){
  const r=run(path,extra);
  assert.equal(r.status,1);
  assert.match(r.stderr,/private NVIDIA credential file required/);
  assert.ok(!existsSync(join(root,"results"))&&!r.stdout.includes("MOCK_AUTH_OK"));
  rejected++;
 }
 reject();reject(file);reject(root);
 writeFileSync(file,key,{mode:0o600});
 symlinkSync(file,link);
 reject(link);reject("fixture");reject(file,{NVIDIA_API_KEY:key});
 chmodSync(file,0o644);reject(file);chmodSync(file,0o600);
 for(const bad of [""," ","a\nb","x".repeat(4097),"a\0b","é"]){
  writeFileSync(file,bad);reject(file);
 }
 writeFileSync(file,key+"\n");chmodSync(file,0o400);
 const r=run(file);
 assert.equal(r.status,2);
 assert.equal(r.stdout.split("MOCK_AUTH_OK").length-1,1);
 const result=JSON.parse(readFileSync(join(root,"results/mock0-A/result.json")));
 assert.equal(result.status,"unsettled");
 assert.equal(result.requests,1);
 assert.equal(result.attempts[0].http,429);
 for(const entry of readdirSync(root,{recursive:true,withFileTypes:true})){
  const path=join(entry.parentPath,entry.name);
  if(entry.isFile()&&path!==file)assert.ok(!readFileSync(path).includes(key),"fixture persisted");
 }
 console.log({rejected,mockRequests:1,retries:0,hostedInference:0});
}finally{
 rmSync(root,{recursive:true,force:true});
}
