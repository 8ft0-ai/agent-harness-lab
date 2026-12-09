// Issue #6: offline-only native NVIDIA-profile transport and physical request cap.
// Run with the frozen Pi dependency graph installed beside this file in /work,
// in a non-root, network-disabled Docker container. No real API credentials.
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {spawn} from "node:child_process";
import {createInterface} from "node:readline";
import {mkdtemp,mkdir,writeFile,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {performance} from "node:perf_hooks";

const MODEL="nvidia/nemotron-3.5-lightning-30b-a3b";
const CLI="/work/node_modules/.bin/pi";
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const root=await mkdtemp(join(tmpdir(),"pi-direct-guard-"));
const guard=String.raw`
import {openSync,writeSync,fsyncSync,closeSync} from "node:fs";
import {performance} from "node:perf_hooks";
const endpoint=process.env.PI_FIXTURE_ENDPOINT;
const ledger=process.env.PI_FIXTURE_LEDGER;
if(!/^http:\/\/127\.0\.0\.1:[0-9]+\/v1\/chat\/completions$/.test(endpoint||"")||!ledger)
  throw Error("offline fixture configuration required");
const expected="nvidia/nemotron-3.5-lightning-30b-a3b";
const original=globalThis.fetch.bind(globalThis);
const deadline=performance.now()+20000;
let admitted=0,reserved=0;
function record(row){
 const fd=openSync(ledger,"a",0o600);
 try{writeSync(fd,JSON.stringify(row)+"\n");fsyncSync(fd);}finally{closeSync(fd);}
}
function reject(reason){record({event:"rejected",reason});throw Error("fixture guard: "+reason);}
globalThis.fetch=async(input,init={})=>{
 const url=typeof input==="string"?input:input instanceof URL?input.href:input?.url;
 const method=init.method??input?.method;
 if(url!==endpoint||method!=="POST")reject("destination");
 if(typeof init.body!=="string"||Buffer.byteLength(init.body)>100000)reject("body");
 let p;try{p=JSON.parse(init.body);}catch{reject("body");}
 if(!p||p.model!==expected||p.stream!==true||!Number.isInteger(p.max_tokens)||p.max_tokens<1||p.max_tokens>128)
   reject("model_or_output_limit");
 if(admitted>=2||reserved+p.max_tokens>256)reject("request_ceiling");
 const remaining=Math.floor(deadline-performance.now());
 if(remaining<1)reject("elapsed_limit");
 const index=++admitted;reserved+=p.max_tokens;
 record({event:"admitted",index,maxTokens:p.max_tokens,reserved});
 const signals=[AbortSignal.timeout(remaining)];
 if(init.signal)signals.push(init.signal);
 if(input instanceof Request)signals.push(input.signal);
 try{
   const result=await original(input,{...init,redirect:"error",signal:AbortSignal.any(signals)});
   record({event:"http",index,status:result.status});
   return result;
 }catch(e){record({event:"transport_error",index});throw e;}
};
`;
const extension=String.raw`
import {Type} from "typebox";
export default function(pi){
 pi.registerTool({name:"verify_total",label:"Verify total",description:"Check synthetic arithmetic",
   parameters:Type.Object({total:Type.Integer()}),
   async execute(_id,p){return {content:[{type:"text",text:p.total===42?"accepted":"rejected"}],details:{}};}});
}
`;

async function run(mode){
 const home=join(root,mode),agent=join(home,"agent"),workspace=join(home,"workspace");
 const ledger=join(home,"attempts.jsonl"),preload=join(home,"guard.mjs"),ext=join(home,"fixture.ts");
 await mkdir(agent,{recursive:true});await mkdir(workspace);
 await writeFile(preload,guard);await writeFile(ext,extension);
 let wire=0,child,lines,exit;
 const problems=[];
 const server=createServer(async(req,res)=>{
   const n=++wire;
   try{
     assert.ok(n<=2,"unexpected physical provider request");
     assert.equal(req.method,"POST");assert.equal(req.url,"/v1/chat/completions");
     assert.equal(req.headers.authorization,"Bearer synthetic-only");
     let body="";for await(const part of req){body+=part;assert.ok(body.length<=100000);}
     const data=JSON.parse(body);
     assert.equal(data.model,MODEL);assert.equal(data.stream,true);
     assert.equal(data.max_tokens,128);assert.equal(data.stream_options?.include_usage,true);
     assert.deepEqual(data.tools.map(t=>t.function.name),["verify_total"]);
     if(n===2)assert.ok(data.messages.some(m=>m.role==="tool"&&m.tool_call_id==="call_1"&&JSON.stringify(m.content).includes("accepted")));
     res.writeHead(200,{"Content-Type":"text/event-stream"});
     const send=x=>res.write("data: "+JSON.stringify({id:"fixture-"+n,object:"chat.completion.chunk",created:1,model:MODEL,...x})+"\n\n");
     if(n===1||mode==="cap"){
       send({choices:[{index:0,delta:{role:"assistant",tool_calls:[{index:0,id:"call_"+n,type:"function",function:{name:"verify_total",arguments:'{"total":42}'}}]},finish_reason:null}]});
       send({choices:[{index:0,delta:{},finish_reason:"tool_calls"}]});
     }else{
       send({choices:[{index:0,delta:{role:"assistant",content:"accepted"},finish_reason:null}]});
       send({choices:[{index:0,delta:{},finish_reason:"stop"}]});
     }
     send({choices:[],usage:{prompt_tokens:23,completion_tokens:7,total_tokens:30}});
     res.end("data: [DONE]\n\n");
   }catch(e){problems.push(String(e));if(!res.headersSent)res.writeHead(400);res.end("fixture rejected");}
 });
 await new Promise((ok,fail)=>{server.once("error",fail);server.listen(0,"127.0.0.1",ok);});
 try{
   const baseUrl="http://127.0.0.1:"+server.address().port+"/v1";
   await writeFile(join(agent,"models.json"),JSON.stringify({providers:{nvidia:{baseUrl,api:"openai-completions",apiKey:"synthetic-only",models:[{id:MODEL,name:"Lightning synthetic",reasoning:false,input:["text"],contextWindow:8192,maxTokens:128,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}]}}}));
   await writeFile(join(agent,"settings.json"),JSON.stringify({retry:{enabled:false,maxRetries:0,provider:{maxRetries:0,timeoutMs:5000}},compaction:{enabled:false}}));
   child=spawn(CLI,["--mode","rpc","--provider","nvidia","--model",MODEL,"--thinking","off","--no-builtin-tools","--no-mcp","--no-extensions","--no-skills","--no-prompt-templates","--no-context-files","--no-approve","--extension",ext,"--session-dir",join(home,"sessions")],{cwd:workspace,env:{PATH:"/usr/local/bin:/usr/bin:/bin",HOME:home,PI_CODING_AGENT_DIR:agent,PI_OFFLINE:"1",CI:"true",NODE_OPTIONS:"--import="+preload,PI_FIXTURE_ENDPOINT:baseUrl+"/chat/completions",PI_FIXTURE_LEDGER:ledger},stdio:["pipe","pipe","pipe"]});
   const events=[];let stderr="",fault;
   child.stderr.on("data",d=>stderr=(stderr+d).slice(-3000));
   lines=createInterface({input:child.stdout});
   lines.on("line",line=>{try{assert.ok(events.length<1000);events.push(JSON.parse(line));}catch(e){fault=e;}});
   exit=new Promise((ok,fail)=>{child.once("error",fail);child.once("exit",(code,signal)=>ok({code,signal}));});
   const deadline=performance.now()+25000;
   async function wait(f){while(performance.now()<deadline){if(fault)throw fault;const event=events.find(f);if(event)return event;if(child.exitCode!==null||child.signalCode!==null)throw Error("Pi exited: "+stderr);await delay(20);}throw Error("RPC timeout: "+stderr);}
   async function rpc(type,extra={}){child.stdin.write(JSON.stringify({id:type,type,...extra})+"\n");const e=await wait(x=>x.type==="response"&&x.id===type);assert.equal(e.success,true,JSON.stringify(e));return e.data;}
   await rpc("get_state");await rpc("prompt",{message:"Synthetic fixture: verify the total 42, then answer."});
   await wait(e=>e.type==="agent_settled");
   const history=await rpc("get_messages");
   const rows=(await readFile(ledger,"utf8")).trim().split("\n").map(JSON.parse);
   const assistants=history.messages.filter(m=>m.role==="assistant");
   assert.deepEqual(problems,[]);assert.equal(wire,2);
   assert.deepEqual(rows.filter(x=>x.event==="admitted"),[{event:"admitted",index:1,maxTokens:128,reserved:128},{event:"admitted",index:2,maxTokens:128,reserved:256}]);
   assert.deepEqual(rows.filter(x=>x.event==="http"),[{event:"http",index:1,status:200},{event:"http",index:2,status:200}]);
   assert.deepEqual(rows.filter(x=>x.event==="transport_error"),[]);
   assert.equal(assistants.length,mode==="cap"?3:2);
   for(const m of assistants.slice(0,2)){assert.equal(m.provider,"nvidia");assert.equal(m.model,MODEL);assert.equal(m.usage.input,23);assert.equal(m.usage.output,7);}
   assert.equal(assistants[0].stopReason,"toolUse");
   if(mode==="cap"){
      assert.equal(assistants[1].stopReason,"toolUse");assert.equal(assistants[2].stopReason,"error");
      assert.deepEqual(rows.filter(x=>x.event==="rejected"),[{event:"rejected",reason:"request_ceiling"}]);
   }else{
      assert.equal(assistants[1].stopReason,"stop");assert.deepEqual(rows.filter(x=>x.event==="rejected"),[]);
   }
   child.stdin.end();const ended=await Promise.race([exit,delay(2500).then(()=>null)]);assert.equal(ended?.code,0,"Pi did not exit cleanly");
   return {mode,status:"PASS",wireRequests:wire,settledInput:46,settledOutput:14,guardLedger:rows,syntheticUsageOnly:true};
 }finally{
   if(child&&child.exitCode===null&&child.signalCode===null)child.kill("SIGKILL");
   lines?.close();server.closeAllConnections();await new Promise(r=>server.close(r));
 }
}
try{
 const version=JSON.parse(await readFile("/work/node_modules/@earendil-works/pi-coding-agent/package.json","utf8")).version;
 assert.equal(version,"1.8.0");
 const normal=await run("normal"),cap=await run("cap");
 console.log(JSON.stringify({status:"PASS",pi:version,node:process.version,normal,cap,hostedInference:0,scope:"offline synthetic transport guard only"}));
}finally{await rm(root,{recursive:true,force:true});}
