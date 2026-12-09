// Issue #6. Offline-only Pi SDK NVIDIA-profile physical dispatch qualification.
// Run under the frozen dependency graph in a network-disabled Docker container.
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {openSync,writeSync,fsyncSync,closeSync} from "node:fs";
import {mkdtemp,mkdir,writeFile,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {performance} from "node:perf_hooks";
import {createAgentSession,DefaultResourceLoader,ModelRuntime,SessionManager,SettingsManager} from "@earendil-works/pi-coding-agent";
import {Type} from "typebox";

const MODEL="nvidia/nemotron-3.5-lightning-30b-a3b";
const root=await mkdtemp(join(tmpdir(),"pi-direct-guard-"));
async function run(mode){
 const home=join(root,mode),agentDir=join(home,"agent"),cwd=join(home,"workspace");
 await mkdir(agentDir,{recursive:true});await mkdir(cwd);
 let wire=0,session;
 const problems=[],ledger=[];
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
 let timer;
 try{
   const baseUrl="http://127.0.0.1:"+server.address().port+"/v1";
   const endpoint=baseUrl+"/chat/completions";
   const modelsPath=join(agentDir,"models.json");
   await writeFile(modelsPath,JSON.stringify({providers:{nvidia:{baseUrl,api:"openai-completions",apiKey:"synthetic-only",models:[{id:MODEL,name:"Lightning synthetic",reasoning:false,input:["text"],contextWindow:8192,maxTokens:128,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}]}}}));
   const runtime=await ModelRuntime.create({modelsPath,authPath:join(agentDir,"auth.json"),allowModelNetwork:false,refreshOnCreate:false});
   const model=runtime.getModel("nvidia",MODEL);assert.equal(model?.id,MODEL);assert.equal(model?.baseUrl,baseUrl);
   const settingsManager=SettingsManager.inMemory({retry:{enabled:false,maxRetries:0,provider:{maxRetries:0,timeoutMs:5000}},compaction:{enabled:false}});
   const resourceLoader=new DefaultResourceLoader({cwd,agentDir,settingsManager,noSkills:true,noContextFiles:true,noPromptTemplates:true,disabledBuiltinExtensions:["mcp","codemode","tool_search"],extensionFactories:[pi=>{
     pi.registerTool({name:"verify_total",label:"Verify total",description:"Check synthetic arithmetic",parameters:Type.Object({total:Type.Integer()}),
      async execute(_id,p){return {content:[{type:"text",text:p.total===42?"accepted":"rejected"}],details:{}};}});
   }]});
   await resourceLoader.reload();
   ({session}=await createAgentSession({cwd,agentDir,modelRuntime:runtime,model,thinkingLevel:"off",scopedModels:[{model}],resourceLoader,settingsManager,tools:["verify_total"],sessionManager:SessionManager.inMemory(cwd)}));
   assert.deepEqual(session.getActiveToolNames(),["verify_total"]);
   const nativeFetch=globalThis.fetch.bind(globalThis);
   const deadline=performance.now()+20000;
   let admitted=0,reserved=0;
   function record(row){
     const fd=openSync(join(home,"attempts.jsonl"),"a",0o600);
     try{writeSync(fd,JSON.stringify(row)+"\n");fsyncSync(fd);}finally{closeSync(fd);}
     ledger.push(row);
   }
   function reject(reason){record({event:"rejected",reason});throw Error("fixture guard: "+reason);}
   async function guardedFetch(input,init={}){
     const url=typeof input==="string"?input:input instanceof URL?input.href:input?.url;
     if(url!==endpoint||(init.method??input?.method)!=="POST")reject("destination");
     if(typeof init.body!=="string"||Buffer.byteLength(init.body)>100000)reject("body");
     let p;try{p=JSON.parse(init.body);}catch{reject("body");}
     if(!p||p.model!==MODEL||p.stream!==true||!Number.isInteger(p.max_tokens)||p.max_tokens<1||p.max_tokens>128)reject("model_or_output_limit");
     if(admitted>=2||reserved+p.max_tokens>256)reject("request_ceiling");
     const remaining=Math.floor(deadline-performance.now());if(remaining<1)reject("elapsed_limit");
     const index=++admitted;reserved+=p.max_tokens;
     record({event:"admitted",index,maxTokens:p.max_tokens,reserved});
     const signals=[AbortSignal.timeout(remaining)];if(init.signal)signals.push(init.signal);if(input instanceof Request)signals.push(input.signal);
     try{const result=await nativeFetch(input,{...init,redirect:"error",signal:AbortSignal.any(signals)});record({event:"http",index,status:result.status});return result;}
     catch(e){record({event:"transport_error",index});throw e;}
   }
   // Use the public SDK stream-function seam; the stock model runtime and native
   // NVIDIA/OpenAI adapter still construct and parse the actual provider traffic.
   const nativeStream=session.agent.streamFunction;
   session.agent.streamFunction=(m,context,options)=>{
     assert.equal(m.id,MODEL);assert.equal(m.provider,"nvidia");assert.equal(m.baseUrl,baseUrl);
     return nativeStream(m,context,{...options,fetch:guardedFetch,maxRetries:0,maxTokens:128,timeoutMs:5000});
   };
   let promptError=null;
   try{
     await Promise.race([session.prompt("Synthetic fixture: verify the total 42, then answer."),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("offline test deadline")),23000);})]);
   }catch(e){promptError=String(e);}
   clearTimeout(timer);
   const assistants=session.messages.filter(m=>m.role==="assistant");
   const observed={mode,wire,ledger,activeTools:session.getActiveToolNames(),assistantStops:assistants.map(m=>m.stopReason),promptError};
   console.log(JSON.stringify(observed));
   assert.deepEqual(problems,[]);assert.equal(wire,2);
   assert.deepEqual(ledger.filter(x=>x.event==="admitted"),[{event:"admitted",index:1,maxTokens:128,reserved:128},{event:"admitted",index:2,maxTokens:128,reserved:256}]);
   assert.deepEqual(ledger.filter(x=>x.event==="http"),[{event:"http",index:1,status:200},{event:"http",index:2,status:200}]);
   assert.deepEqual(ledger.filter(x=>x.event==="transport_error"),[]);
   assert.equal(assistants.length,mode==="cap"?3:2);
   for(const m of assistants.slice(0,2)){assert.equal(m.provider,"nvidia");assert.equal(m.model,MODEL);assert.equal(m.usage.input,23);assert.equal(m.usage.output,7);}
   assert.equal(assistants[0].stopReason,"toolUse");
   if(mode==="cap"){
     assert.equal(assistants[1].stopReason,"toolUse");assert.equal(assistants[2].stopReason,"error");
     assert.deepEqual(ledger.filter(x=>x.event==="rejected"),[{event:"rejected",reason:"request_ceiling"}]);
   }else{
     assert.equal(promptError,null);assert.equal(assistants[1].stopReason,"stop");assert.deepEqual(ledger.filter(x=>x.event==="rejected"),[]);
   }
   return {mode,status:"PASS",wireRequests:wire,settledInput:46,settledOutput:14,guardLedger:ledger,syntheticUsageOnly:true};
 }finally{clearTimeout(timer);session?.dispose();server.closeAllConnections();await new Promise(r=>server.close(r));}
}
try{
 const version=JSON.parse(await readFile("/work/node_modules/@earendil-works/pi-coding-agent/package.json","utf8")).version;
 assert.equal(version,"1.8.0");
 const normal=await run("normal"),cap=await run("cap");
 console.log(JSON.stringify({status:"PASS",pi:version,node:process.version,normal,cap,hostedInference:0,scope:"offline synthetic transport guard only"}));
}finally{await rm(root,{recursive:true,force:true});}
