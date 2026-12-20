// #6: paired synthetic-task pilot using stock Pi 1.8.0 and its native SDK.
// Default has no live route. Live use requires a separate owner-approved manifest.
// No model-authored code, shell, network tools, or access outside task.json.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createServer} from "node:http";
import {constants,fstatSync,readSync,openSync,writeSync,fsyncSync,closeSync,mkdirSync,writeFileSync,readFileSync,renameSync} from "node:fs";
import {isAbsolute,join,resolve} from "node:path";
import {performance} from "node:perf_hooks";
import {createAgentSession,DefaultResourceLoader,ModelRuntime,SessionManager,SettingsManager} from "@earendil-works/pi-coding-agent";
import {Type} from "typebox";

const {BREAKERS,repetitionGuard}=await import("./breakers.mjs");
const cohort=JSON.parse(readFileSync(new URL("./cohort.json",import.meta.url),"utf8"));
const development=JSON.parse(readFileSync(new URL("./development.json",import.meta.url),"utf8"));
const MODEL=cohort.model, ENDPOINT="https://integrate.api.nvidia.com/v1/chat/completions";
// Proposed ceilings only. The offline fixture uses separate synthetic ceilings.
const PROPOSED={requests:6,outputPerRequest:4096,outputReserved:24576,requestBytes:32768,tools:12,elapsedMs:300000,requestTimeoutMs:90000};
const FIXTURE={requests:6,outputPerRequest:512,outputReserved:3072,requestBytes:32768,tools:12,elapsedMs:30000,requestTimeoutMs:5000};
const expected=development.expected; // separate development fixtures only
const sha=x=>createHash("sha256").update(x).digest("hex");
const sourceHashes=Object.fromEntries(["driver.mjs","cohort.json","grade.mjs","development.json"].map(n=>[n,sha(readFileSync(new URL("./"+n,import.meta.url)))]));
const plain=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const integer=x=>Number.isSafeInteger(x)&&x>=0;
const exactKeys=(x,keys)=>plain(x)&&Object.keys(x).sort().join(",")===keys.slice().sort().join(",");
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const writeJSON=(path,data)=>{const tmp=path+".tmp";const fd=openSync(tmp,"wx",0o600);try{writeSync(fd,JSON.stringify(data,null,2)+"\n");fsyncSync(fd);}finally{closeSync(fd);}renameSync(tmp,path);};
// Resolve once after approval, before creating any experiment state.
function readPilotKey(){
 const path=process.env.NVIDIA_API_KEY_FILE;
 const bytes=Buffer.alloc(4097);
 let fd;
 try{
  if("NVIDIA_API_KEY" in process.env||!path||!isAbsolute(path))throw Error();
  fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
  const stat=fstatSync(fd);
  if(!stat.isFile()||stat.uid!==process.getuid()||(stat.mode&0o077)!==0||
     stat.size<1||stat.size>=bytes.length)throw Error();
  const n=readSync(fd,bytes,0,bytes.length,0);
  if(n!==stat.size)throw Error();
  const value=bytes.toString("latin1",0,n).replace(/\r?\n$/,"");
  if(!/^[!-~]+$/.test(value))throw Error();
  return value;
 }catch{
  throw Error("private NVIDIA credential file required");
 }finally{
  bytes.fill(0);
  if(fd!==undefined)closeSync(fd);
 }
}

function verify(task,text){
 if(typeof text!=="string"||text.length>4096)return "REJECT: candidate size or format";
 if(!/^\s*\{\s*"values"\s*:\s*\[[^\[\]{}]*\]\s*\}\s*$/.test(text))return "REJECT: required single values object";
 let x;try{x=JSON.parse(text);}catch{return "REJECT: invalid JSON";}
 if(!exactKeys(x,["values"])||!Array.isArray(x.values)||x.values.length!==task.check.length)return "REJECT: required values vector";
 const v=x.values;
 if(task.kind==="quantity"){
  if(!v.every(x=>Number.isSafeInteger(x)&&(task.check.signed||x>=0)))return "REJECT: integer quantity/domain constraint";
  for(const p of task.check.partitions)if(p.indices.reduce((n,i)=>n+v[i],0)!==p.sum)return "REJECT: subtotal reconciliation failed for positions "+p.indices.map(i=>i+1).join(", ");
  if(v.reduce((a,b)=>a+b,0)!==task.check.sum)return "REJECT: aggregate reconciliation failed";
 }else if(task.kind==="order"){
  if(new Set(v).size!==v.length||!v.every(n=>task.data.nodes.includes(n)))return "REJECT: node coverage";
  const edges=[...task.data.edges,...task.data.conditional.filter(x=>task.data.flags[x[2]]).map(x=>x.slice(0,2))];
  const bad=edges.find(([a,b])=>v.indexOf(a)>=v.indexOf(b));if(bad)return "REJECT: precedence violation "+bad.join(" before ");
  for(let i=0;i<v.length;i++){const eligible=v.slice(i).filter(n=>edges.every(([a,b])=>b!==n||v.indexOf(a)<i));if(eligible.some(n=>task.data.priority[n]<task.data.priority[v[i]]||(task.data.priority[n]===task.data.priority[v[i]]&&n<v[i])))return "REJECT: priority rule violation at position "+(i+1);}
 }else if(task.kind==="status"){
  if(!v.every(s=>task.check.allowed.includes(s)))return "REJECT: invalid status";
  for(const [k,n] of Object.entries(task.check.counts))if(v.filter(s=>s===k).length!==n)return "REJECT: aggregate status reconciliation failed for "+k;
 }else throw Error("unknown task");
 return "PASS: checked invariants only; final correctness is not guaranteed";
}
function wrong(task){const v=[...expected[task.id]];if(task.kind==="quantity")v[0]++;else if(task.kind==="order")v.sort();else v[0]="CLOSED";return v;}
function jsonValues(v){return JSON.stringify({values:v});}
function fixture(task,arm,control){
 let wire=0;const issues=[];
 const server=createServer(async(req,res)=>{
  const n=++wire;
  try{
   assert.equal(req.method,"POST");assert.equal(req.url,"/v1/chat/completions");assert.equal(req.headers.authorization,"Bearer synthetic-only");
   let body="";for await(const c of req){body+=c;assert.ok(body.length<=32768);}
   const p=JSON.parse(body);assert.equal(p.model,MODEL);assert.equal(p.stream,true);assert.equal(p.stream_options?.include_usage,true);
   assert.deepEqual(p.tools.map(t=>t.function.name).sort(),arm==="A"?["read"]:["read","verify_candidate"]);assert.equal(p.messages.some(m=>m.role==="user"&&JSON.stringify(m.content).includes("Before final submission, consider using verify_candidate")),arm==="C");
   if(control==="quota"){res.writeHead(429,{"Content-Type":"application/json","Retry-After":"0"});res.end('{"error":{"message":"synthetic quota","type":"rate_limit_error"}}');return;}
   if(control==="cancel"){res.writeHead(200,{"Content-Type":"text/event-stream"});res.flushHeaders();return;}
   if(n===2)assert.ok(p.messages.some(m=>m.role==="tool"&&m.tool_call_id==="read_1"&&String(m.content).includes(task.data?Object.keys(task.data)[0]:"data")),"read result absent");
   if(n===3)assert.ok(p.messages.some(m=>m.role==="tool"&&m.tool_call_id==="verify_2"&&String(m.content).includes("REJECT")));
   if(n===4)assert.ok(p.messages.some(m=>m.role==="tool"&&m.tool_call_id==="verify_3"&&String(m.content).includes("PASS")));
   const model=control==="identity"?"synthetic-wrong-model":MODEL;
   const call=(id,name,args)=>({index:0,id,type:"function",function:{name,arguments:JSON.stringify(args)}});
   let delta,finish;
   if(control==="length"||control==="length-missing-usage"){delta={role:"assistant",content:jsonValues(expected[task.id])};finish="length";}
   else if(n===1){delta={role:"assistant",tool_calls:[call("read_1","read",{path:control==="path"?"../agent/models.json":"task.json"})]};finish="tool_calls";}
   else if(arm!=="A"&&(n===2||n===3)){delta={role:"assistant",tool_calls:[call("verify_"+n,"verify_candidate",{candidate:jsonValues(n===2?wrong(task):expected[task.id])})]};finish="tool_calls";}
   else{delta={role:"assistant",content:jsonValues(expected[task.id])};finish="stop";}
   res.writeHead(200,{"Content-Type":"text/event-stream"});
   const send=x=>res.write("data: "+JSON.stringify({id:"fixture-"+n,object:"chat.completion.chunk",created:1,model,...x})+"\n\n");
   send({choices:[{index:0,delta,finish_reason:null}]});send({choices:[{index:0,delta:{},finish_reason:finish}]});
   if(!["missing-usage","length-missing-usage"].includes(control)){const output=control==="length"?p.max_tokens:7;send({choices:[],usage:{prompt_tokens:23,completion_tokens:output,total_tokens:23+output}});}
   res.end("data: [DONE]\n\n");
  }catch(e){issues.push(String(e));if(!res.headersSent)res.writeHead(400);res.end("fixture assertion failed");}
 });
 return {server,issues,wire:()=>wire};
}
async function run(root,task,arm,{live=false,budget,control=""}){
 const dir=join(root,task.id+"-"+arm+(control?"-"+control:""));
 mkdirSync(dir,{mode:0o700});const cwd=join(dir,"workspace"),agentDir=join(dir,"profile");mkdirSync(cwd,{mode:0o700});mkdirSync(agentDir,{mode:0o700});
 writeJSON(join(cwd,"task.json"),{id:task.id,instruction:task.instruction,data:task.data});
 const path=join(cwd,"task.json");
 const repeated=repetitionGuard();
 let breaker=null,peakBytes=0,peakMs=0;
 const trip=reason=>{breaker??=reason;budgetLimited=true;};
 const ledger=[],attempts=[],verification=[];let session,server,fx,timer,active=null,blocked=0,toolCalls=0,reserved=0,stopReason=null,failed=false,budgetLimited=false;
 const record=row=>{const v={seq:ledger.length+1,...row};const fd=openSync(join(dir,"journal.jsonl"),"a",0o600);try{writeSync(fd,JSON.stringify(v)+"\n");fsyncSync(fd);}finally{closeSync(fd);}ledger.push(v);};
 const reject=reason=>{record({event:"rejected",reason});if(reason==="request_ceiling"||reason==="elapsed_limit"||reason==="request_bytes")trip(reason);failed=true;throw Error("dispatch rejected: "+reason);};
 const aborter=new AbortController();const start=performance.now(),deadline=start+budget.elapsedMs;
 let finalText=null,inputTokens=0,outputTokens=0;
 try{
  let endpoint=ENDPOINT,apiKey;
  if(live){apiKey=pilotKey;}
  else{fx=fixture(task,arm,control);server=fx.server;await new Promise((ok,fail)=>{server.once("error",fail);server.listen(0,"127.0.0.1",ok);});endpoint="http://127.0.0.1:"+server.address().port+"/v1/chat/completions";apiKey="synthetic-only";}
  const baseUrl=endpoint.slice(0,-"/chat/completions".length),modelsPath=join(agentDir,"models.json");
  // The live key stays in process memory, never the profile or journal.
  writeJSON(modelsPath,{providers:{nvidia:{baseUrl,api:"openai-completions",...(live?{}:{apiKey:"synthetic-only"}),models:[{id:MODEL,name:"Lightning",reasoning:false,input:["text"],contextWindow:mode==="--breakers"?1000000:32768,maxTokens:budget.outputPerRequest,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}]}}});
  const runtime=await ModelRuntime.create({modelsPath,authPath:join(agentDir,"auth.json"),allowModelNetwork:false,refreshOnCreate:false});
  if(live)await runtime.setRuntimeApiKey("nvidia",apiKey);
  const model=runtime.getModel("nvidia",MODEL);assert.equal(model?.id,MODEL);assert.equal(model?.baseUrl,baseUrl);
  const settingsManager=SettingsManager.inMemory({retry:{enabled:false,maxRetries:0,provider:{maxRetries:0,timeoutMs:budget.requestTimeoutMs}},compaction:{enabled:false}});
  const resourceLoader=new DefaultResourceLoader({cwd,agentDir,settingsManager,noSkills:true,noContextFiles:true,noPromptTemplates:true,disabledBuiltinExtensions:["mcp","codemode","tool_search"],extensionFactories:arm!=="A"?[pi=>{
   pi.registerTool({name:"verify_candidate",label:"Verify candidate",description:"Check a proposed JSON answer against deterministic public task invariants. Does not certify correctness.",parameters:Type.Object({candidate:Type.String()}),async execute(_id,p){const feedback=verify(task,p.candidate);verification.push({candidate:p.candidate,feedback});record({event:"verification",feedback});return {content:[{type:"text",text:feedback}],details:{}};}});
  }]:[]});
  await resourceLoader.reload();
  const names=arm==="A"?["read"]:["read","verify_candidate"];
  ({session}=await createAgentSession({cwd,agentDir,modelRuntime:runtime,model,thinkingLevel:"off",scopedModels:[{model}],resourceLoader,settingsManager,tools:names,sessionManager:SessionManager.inMemory(cwd)}));
  assert.deepEqual(session.getActiveToolNames().sort(),names.slice().sort());
  const nativeTool=session.agent.beforeToolCall;
  session.agent.beforeToolCall=async(ctx,signal)=>{
   const name=ctx.toolCall.name;toolCalls++;
   const overBudget=toolCalls>budget.tools;if(overBudget)trip("tools");
   const loop=mode==="--breakers"&&repeated(name,ctx.args);
   if(loop)trip("repetition");
   const valid=names.includes(name)&&!overBudget&&!loop&&!failed&&!aborter.signal.aborted&&(name!=="read"||(typeof ctx.args?.path==="string"&&(ctx.args.path==="task.json"||ctx.args.path===path)));
   record({event:"tool",name,allowed:valid});
   if(!valid){blocked++;failed=true;return {block:true,terminate:true,reason:"tool outside frozen task boundary"};}
   return nativeTool?.(ctx,signal);
  };
  const nativeFetch=globalThis.fetch.bind(globalThis);
  async function guardedFetch(input,init={}){
   const url=typeof input==="string"?input:input instanceof URL?input.href:input?.url;
   if(failed||aborter.signal.aborted)reject("previous_failure");
   if(active&&!active.settled)reject("unsettled_previous_attempt");
   if(url!==endpoint||(init.method??input?.method)!=="POST")reject("destination");
   if(typeof init.body!=="string")reject("body");
   peakBytes=Math.max(peakBytes,Buffer.byteLength(init.body));
   if(peakBytes>budget.requestBytes)reject("request_bytes");
   let p;try{p=JSON.parse(init.body);}catch{reject("body");}
   if(!p||p.model!==MODEL||p.stream!==true||!integer(p.max_tokens)||p.max_tokens<1||p.max_tokens>budget.outputPerRequest)reject("model_or_output_limit");
   if(attempts.length>=budget.requests||reserved+p.max_tokens>budget.outputReserved)reject("request_ceiling");
   const remaining=Math.floor(deadline-performance.now());if(remaining<1)reject("elapsed_limit");
   active={started:performance.now(),index:attempts.length+1,reserved:p.max_tokens,settled:false,usage:null,reportedModel:null,responseId:null,charge:"absent",http:null};attempts.push(active);reserved+=p.max_tokens;
   record({event:"admitted",index:active.index,requestSha256:sha(init.body),bytes:Buffer.byteLength(init.body),maxTokens:p.max_tokens,reserved});
   const current=active,timeout=AbortSignal.timeout(Math.min(remaining,budget.requestTimeoutMs));
   timeout.addEventListener("abort",()=>{
    if(!current.settled&&active===current&&!failed){trip(remaining<=budget.requestTimeoutMs?"session_timeout":"request_timeout");failed=true;}
   },{once:true});
   const signals=[aborter.signal,timeout];if(init.signal)signals.push(init.signal);if(input instanceof Request)signals.push(input.signal);
   try{
    const response=await nativeFetch(input,{...init,redirect:"error",signal:AbortSignal.any(signals)});
    active.http=response.status;record({event:"http",index:active.index,status:response.status});
    if(!response.ok){failed=true;breaker="provider_http";}
    return response;
   }catch(e){failed=true;record({event:"transport_error",index:active.index});throw e;}
  }
  async function wireEvent(data,m){
   if(!active||active.settled||!plain(data)||m.id!==MODEL)reject("unexpected_stream_event");
   if(typeof data.model==="string"){
    if(data.model!==MODEL)reject("reported_model_identity");
    active.reportedModel=data.model;
   }
   if(typeof data.id==="string"&&data.id.length<=512){
    if(active.responseId&&active.responseId!==data.id)reject("response_id_changed");
    active.responseId=data.id;
   }
   if(data.usage!==undefined&&data.usage!==null){
    const u=data.usage;
    if(!plain(u)||![u.prompt_tokens,u.completion_tokens,u.total_tokens].every(integer)||u.total_tokens!==u.prompt_tokens+u.completion_tokens||u.completion_tokens>active.reserved)reject("invalid_usage");
    const observed={input:u.prompt_tokens,output:u.completion_tokens,total:u.total_tokens};
    if(continuation){
     const cache=continuation.cachePartition(u);
     if(!cache)reject("invalid_cache_usage");
     Object.assign(observed,cache);
    }
    if(active.usage&&!same(active.usage,observed))reject("usage_changed");
    if(u.cost!==undefined){if(u.cost!==0)reject("nonzero_or_unknown_charge");active.charge="provider_reported_zero";}
    active.usage=observed;record({event:"usage",index:active.index,usage:observed,model:active.reportedModel,responseId:active.responseId,charge:active.charge});
   }
  }
  // Close a physical attempt only after the corresponding native assistant message.
  session.subscribe(e=>{
   if(e.type!=="message_end"||e.message?.role!=="assistant")return;
   const m=e.message;stopReason=m.stopReason;
   if(active&&!active.settled){
    peakMs=Math.max(peakMs,Math.round(performance.now()-active.started));
    const u=active.usage;
    const ok=!failed&&active.http===200&&active.reportedModel===MODEL&&active.responseId&&u&&m.model===MODEL&&m.provider==="nvidia"&&(
     continuation ? continuation.usageMatches({prompt_tokens:u.input,completion_tokens:u.output,total_tokens:u.total,
      prompt_tokens_details:{cached_tokens:u.read,cache_write_tokens:u.written}},m.usage,budget.outputPerRequest)
      : m.usage?.input===u.input&&m.usage?.output===u.output&&m.usage?.totalTokens===u.total
    )&&!["error","aborted"].includes(m.stopReason);
    if(ok){active.settled=true;inputTokens+=u.input;outputTokens+=u.output;record({event:"settled",index:active.index,stopReason:m.stopReason});
     if(m.stopReason==="length"){trip("length");failed=true;}
    }
    else{failed=true;record({event:"unsettled",index:active.index,stopReason:m.stopReason});}
   }else if(["error","aborted"].includes(m.stopReason))failed=true;
   finalText=m.content?.filter(c=>c.type==="text").map(c=>c.text).join("")??null;
  });
  const nativeStream=session.agent.streamFunction;
  session.agent.streamFunction=(m,context,options)=>{
   if(m.id!==MODEL||m.provider!=="nvidia"||m.baseUrl!==baseUrl)reject("model_route");
   return nativeStream(m,context,{...options,apiKey,fetch:guardedFetch,onProviderStreamEvent:wireEvent,maxRetries:0,maxTokens:budget.outputPerRequest,timeoutMs:budget.requestTimeoutMs,temperature:1});
  };
  record({event:"start",task:task.id,arm,mode:live?"live":"fixture",budget,model:MODEL,sourceHashes});
  timer=setTimeout(()=>{if(!failed)trip("session_timeout");failed=true;aborter.abort();record({event:"deadline"});void session.abort().catch(()=>{});},Math.max(1,deadline-performance.now()));
  await session.prompt("Read task.json and solve the task. Use only the enabled tools if helpful. Return only the requested JSON object."+(arm==="C"?" Before final submission, consider using verify_candidate to check your proposed answer and correct any identified constraint violations. You choose whether to call it.":""));
 }catch(e){failed=true;record({event:"run_error",category:e?.name??"Error"});}
 finally{clearTimeout(timer);aborter.abort();session?.dispose();if(server){server.closeAllConnections();await new Promise(r=>server.close(r));}}
 const allSettled=attempts.every(a=>a.settled);
 const status=!failed&&stopReason==="stop"&&attempts.length>0&&allSettled?"complete":budgetLimited&&allSettled?"budget_limited":"unsettled";
 const result={breaker,peakBytes,peakMs,task:task.id,arm,status,mode:live?"live":"fixture",finalText,requests:attempts.length,toolCalls,blocked,verification,inputTokens,outputTokens,unsettled:attempts.filter(a=>!a.settled).length,reserved,elapsedMs:Math.round(performance.now()-start),attempts,chargeVerified:false};
 record({event:"end",status,unsettled:result.unsettled});writeJSON(join(dir,"result.json"),result);
 if(fx){assert.deepEqual(fx.issues,[]);assert.equal(fx.wire(),attempts.length,"physical attempt mismatch");}
 console.log(JSON.stringify({task:task.id,arm,control,status,requests:result.requests,toolCalls,unsettled:result.unsettled,blocked,verified:verification.map(v=>v.feedback.slice(0,6))}));
 return result;
}
const mode=process.argv[2]??"--offline";
const root=process.argv[3]&&resolve(process.argv[3]);
assert.ok(root,"usage: driver.mjs --offline NEW_RESULTS_DIRECTORY | --live NEW_RESULTS_DIRECTORY APPROVAL_JSON");
let live=false,budget=FIXTURE,pilotKey;
let continuation,segment;
if(mode==="--continue"||mode==="--breakers"){
 continuation=await import("./continuation.mjs");
 const frozen=continuation.plan();
 if(mode==="--continue")segment=frozen;
 const {GITHUB_SHA,GITHUB_REF,GITHUB_RUN_ATTEMPT,PILOT_APPROVAL}=process.env;
 assert.match(GITHUB_SHA??"",/^[a-f0-9]{40}$/);
 assert.equal(GITHUB_REF,"refs/heads/main");
 assert.equal(GITHUB_RUN_ATTEMPT,"1");
 assert.equal(PILOT_APPROVAL,(mode==="--breakers"?"free-breakers-v1-":"free-4-24-")+GITHUB_SHA);
 pilotKey=process.env.PILOT_NVIDIA_KEY;
 delete process.env.PILOT_NVIDIA_KEY;
 if(!pilotKey||!/^[!-~]{1,4096}$/.test(pilotKey))throw Error("hosted credential unavailable");
 live=true;budget=mode==="--breakers"?BREAKERS:PROPOSED;
}else if(mode==="--live"){
 // This is an operator gate, not an entitlement attestation or a secure authorisation token.
 const approval=JSON.parse(readFileSync(process.argv[4],"utf8"));
 assert.equal(approval.kind,"owner-approved-pi-verification-adoption/v1");assert.equal(approval.model,MODEL);assert.equal(approval.endpoint,ENDPOINT);
 assert.equal(approval.expenditureAUD,0);assert.equal(approval.freeEndpointConfirmed,true);
 assert.deepEqual(approval.sourceHashes,sourceHashes);assert.deepEqual(approval.budget,PROPOSED);assert.equal(approval.sessions,24);assert.equal(approval.aggregateRequests,144);assert.equal(approval.aggregateReservedOutput,589824);assert.equal(approval.aggregateSessionMs,7200000);
 pilotKey=readPilotKey();
 live=true;budget=PROPOSED;
}else assert.ok(["--offline","--offline-regression"].includes(mode),"unsupported mode");
const activeCohort=segment?{...cohort,order:segment.cells}:live?cohort:development;
assert.equal(cohort.tasks.length,8);assert.equal(cohort.order.length,24);assert.equal(new Set(cohort.tasks.map(t=>t.id)).size,8);assert.equal(new Set(cohort.order.map(x=>x.join(":"))).size,24);for(const t of cohort.tasks)assert.deepEqual(cohort.order.filter(x=>x[0]===t.id).map(x=>x[1]).sort(),["A","B","C"]);
mkdirSync(root,{mode:0o700});writeJSON(join(root,"manifest.json"),{cohort:activeCohort.version,mode:live?"live":"fixture",sourceHashes,model:MODEL,budget,order:activeCohort.order,...(segment?{prior:segment.prior,limits:segment.limits,revision:process.env.GITHUB_SHA}:{})});
const cohortStart=performance.now();
if(mode!=="--offline-regression")for(const [id,arm] of activeCohort.order){
 if(mode==="--breakers"&&performance.now()-cohortStart>=300*60000){process.exitCode=2;break;}
 const task=activeCohort.tasks.find(t=>t.id===id);const result=await run(root,task,arm,{live,budget});
 if(!live){assert.equal(result.status,"complete");assert.equal(result.requests,arm==="A"?2:4);assert.equal(result.toolCalls,arm==="A"?1:3);assert.equal(result.inputTokens,23*result.requests);assert.equal(result.outputTokens,7*result.requests);if(arm!=="A"){assert.equal(result.verification.length,2);assert.ok(result.verification[0].feedback.startsWith("REJECT"));assert.ok(result.verification[1].feedback.startsWith("PASS"));}}
 // A live operational failure stops the remaining cohort; never retry or replace a cell.
 else if(result.status==="unsettled"){console.log(JSON.stringify({status:"STOP",task:id,arm}));process.exitCode=2;break;}
}
if(!live){
 let verifierControls=0;for(const t of development.tasks){assert.ok(verify(t,jsonValues(expected[t.id])).startsWith("PASS"));assert.ok(verify(t,jsonValues(wrong(t))).startsWith("REJECT"));assert.ok(verify(t,`{"values":[],"values":${JSON.stringify(expected[t.id])}}`).startsWith("REJECT"));verifierControls+=3;}
 // A subtotal-preserving wrong candidate is deliberately not certified by the verifier.
 const partial=development.tasks[0],swapped=[...expected[partial.id]];[swapped[0],swapped[1]]=[swapped[1],swapped[0]];assert.ok(verify(partial,jsonValues(swapped)).startsWith("PASS"));verifierControls++;
 const t=development.tasks[0];
 const controls=[
  ["quota","A",FIXTURE,1],["cap","B",{...FIXTURE,requests:2},2],["cancel","A",{...FIXTURE,elapsedMs:1500,requestTimeoutMs:1000},1],
  ["identity","A",FIXTURE,1],["missing-usage","A",FIXTURE,1],["path","A",FIXTURE,1]
 ];
 const lengthControls=[["length","A",FIXTURE,1],["length-missing-usage","A",FIXTURE,1]];
 const selected=mode==="--offline-regression"?lengthControls:[...controls,...lengthControls];
 for(const [control,arm,limits,count] of selected){const r=await run(root,t,arm,{budget:limits,control});assert.equal(r.status,["cap","length"].includes(control)?"budget_limited":"unsettled");assert.equal(r.requests,count);if(control==="path")assert.equal(r.blocked,1);
  if(control==="length"){assert.equal(r.attempts[0].settled,true);assert.equal(r.unsettled,0);assert.equal(r.inputTokens,23);assert.equal(r.outputTokens,FIXTURE.outputPerRequest);assert.equal(r.toolCalls,0);}
  if(control==="length-missing-usage"){assert.equal(r.unsettled,1);assert.equal(r.attempts[0].usage,null);assert.equal(r.inputTokens,0);assert.equal(r.outputTokens,0);}
 }
 console.log(JSON.stringify({status:"OFFLINE_PASS",matchedRuns:mode==="--offline-regression"?0:development.order.length,negativeControls:selected.length,verifierControls,hostedInference:0,sourceHashes}));
}
