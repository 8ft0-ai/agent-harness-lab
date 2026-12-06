// Bounded tool-free mediated native continuation; default mock only, live requires explicit mode.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile,readdir,lstat,mkdtemp,appendFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createInterface} from 'node:readline';

const [phase,revision,runId,runnerWitness,sourceRun,mode='mock']=process.argv.slice(2);
assert(['mock','live'].includes(mode));
const live=mode==='live';
assert(['seed','resume'].includes(phase));
assert(/^[0-9a-f]{40}$/.test(revision));
assert(/^[0-9]+$/.test(runId) && /^[0-9]+$/.test(sourceRun));
assert(/^[0-9a-f]{64}$/.test(runnerWitness));
const root='/tmp/native-qualification', cwd='/tmp/fixture', store=join(root,'sessions');
const transfer='/transfer', cli='/opt/dsh/node_modules/.bin/dsh';
const model='nvidia/nemotron-3.5-lightning-30b-a3b', route='qualification-native';
const key='synthetic-native-only', seedPrompt='Return exactly SESSION_CANARY_73C18. Do not use tools.';
const canary='SESSION_CANARY_73C18', resumePrompt='Repeat your previous answer exactly. Do not use tools.';
const budget=512;
const requestId=live?'dsh-20261206-native-'+phase+'-02':'dsh-native-mock-'+phase;
let relayResult;
const digest=b=>createHash('sha256').update(b).digest('hex');
const lock='e698ccc70d017fca3d65f81e18cb6bcad74b51ba89117b3eb1e7b858aa8d5035';
assert.equal(digest(await readFile('/opt/dsh/package-lock.json')),lock);
const nativePath=id=>join('--tmp-fixture--',id,'session.v4.jsonl');
const validId=id=>typeof id==='string'&&/^session-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id);
const checkLog=(b,id)=>{
  assert(b.length>0 && b.length<=4*1024*1024 && b.at(-1)===10,'complete bounded JSONL');
  const rows=b.toString('utf8').trimEnd().split('\n').map(JSON.parse);
  assert.equal(rows[0].id,id); assert.equal(rows[0].cwd,cwd);
  assert.equal(rows[0].version,4);
  assert(!b.includes(Buffer.from(key)),'credential in checkpoint');
  assert(b.includes(Buffer.from(canary)),'missing synthetic history');
  return rows;
};
function expectedReminder(cwd) {
  assert.equal(cwd,'/tmp/fixture');
  return [
    '<system-reminder>',
    'The following information describes your current session:',
    '',
    'Current working directory: "'+cwd+'".',
    '',
    'Current DSH file policy: workspace-write. Any available operation enforced by the DSH file sandbox may modify files under the session workspace: "'+cwd+'". Some platform temporary areas may also be writable.',
    '',
    'Approval prompts are disabled in this session: actions that require approval are rejected automatically — do not request sandbox escalation (do not set `sandbox_permissions`).',
    '',
    'You are the root agent. Your name is "lead".',
    '',
    'To message other agents, use send_message({ agent: "<agent-name>", message: "..." }).',
    'Use list_agents({}) to find your collaborator agents and their names.',
    '</system-reminder>'
  ].join('\n');
}

function makeRequest(body){
  assert(Array.isArray(body.messages)&&body.messages.length<=40);
  const messages=body.messages.map(m=>{
    assert(['system','user','assistant'].includes(m.role),'unexpected history role');
    assert(!m.tool_calls?.length,'unexpected tool history');
    const content=typeof m.content==='string'?m.content:
      (Array.isArray(m.content)&&m.content.every(x=>x.type==='text'&&typeof x.text==='string')?m.content.map(x=>x.text).join('\n'):null);
    assert(typeof content==='string'&&Buffer.byteLength(JSON.stringify({role:m.role,content}))<=24000);
    return {role:m.role,content};
  });
  const history=messages.filter(m=>m.role!=='system');
  const reminder=expectedReminder(cwd);
  assert.equal(messages.filter(m=>m.role==='system').length,1);
  assert.equal(messages[0].role,'system');
  const required=phase==='seed'?[{role:'user',content:seedPrompt}]:[{role:'user',content:seedPrompt},{role:'assistant',content:canary},{role:'user',content:resumePrompt}];
  // The stock harness may emit the same exact workspace reminder in either turn.
  assert(history.some(m=>m.role==='user'&&m.content===reminder));
  assert.deepEqual(history.filter(m=>!(m.role==='user'&&m.content===reminder)),required);
  assert(history.filter(m=>m.role==='user'&&m.content===reminder).length<=2);
  const request={request_id:requestId,model,messages,tools:[],max_output_tokens:body.max_tokens??body.max_completion_tokens,stream:false,retries:0,paid_fallback:false};
  assert(Number.isInteger(request.max_output_tokens)&&request.max_output_tokens>=1&&request.max_output_tokens<=budget);
  assert(Buffer.byteLength(JSON.stringify(request))<=96000);
  return request;
}
function validateReply(request,r) {
  assert(r && r.request_id===request.request_id,'response correlation');
  assert(!r.failure,'relay rejected the provider response');
  assert(r.model===model && r.reported_model===model && r.model_identity_status==='exact_identifier','model identity');
  assert.equal(r.finish_reason,'stop','provider finish');
  assert.equal(r.message?.role,'assistant');
  assert.equal(r.message?.content?.trim(),canary,'synthetic task result');
  assert(!r.message.tool_calls?.length,'unexpected tools');
  assert.equal(r.usage_status,'provider_reported','usage status');
  const {input_tokens:i,output_tokens:o,total_tokens:t}=r.usage??{};
  assert([i,o,t].every(x=>Number.isSafeInteger(x)&&x>=0),'usage counters');
  assert(o<=request.max_output_tokens && t===i+o,'usage accounting');
  assert(['absent','provider_reported_zero'].includes(r.charge_evidence),'charge evidence');
  assert.equal(r.cost_status,'unverified');
  return {content:r.message.content,usage:{prompt_tokens:i,completion_tokens:o,total_tokens:t},chargeEvidence:r.charge_evidence,costStatus:r.cost_status};
}
async function receive(request) {
  if(!live) {
    const mock={request_id:request.request_id,model,reported_model:model,model_identity_status:'exact_identifier',message:{role:'assistant',content:canary},finish_reason:'stop',usage:{input_tokens:11,output_tokens:3,total_tokens:14},usage_status:'provider_reported',charge_evidence:'provider_reported_zero',cost_status:'unverified'};
    for(const bad of [{...mock,request_id:'other'},{...mock,reported_model:'other'},{...mock,usage_status:'incomplete'},{...mock,usage:{input_tokens:11,output_tokens:513,total_tokens:524}},{...mock,charge_evidence:'provider_reported_nonzero'}])assert.throws(()=>validateReply(request,bad));
    return validateReply(request,mock);
  }
  // This is a manual, credential-free handoff to the existing MCP interface.
  // The runtime never connects to NVIDIA or invokes a provider itself.
  console.log('MCP_REQUEST '+JSON.stringify(request));
  const reader=createInterface({input:process.stdin,crlfDelay:Infinity,terminal:false});
  try {
    const line=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{reader.close();reject(Error('relay response deadline'));},140000);
      reader.once('line',line=>{clearTimeout(timer);resolve(line);});
      reader.once('close',()=>{clearTimeout(timer);reject(Error('relay closed'));});
    });
    assert(Buffer.byteLength(line)<=524288,'relay response bound');
    return validateReply(request,JSON.parse(line));
  }finally{reader.close();process.stdin.pause();}
}


let count=0, faults=[];
const server=createServer(async(req,res)=>{
  try {
    count++;
    assert.equal(count,1,'duplicate provider request');
    assert.equal(req.method,'POST'); assert.equal(req.url,'/v1/chat/completions');
    assert.equal(req.headers.authorization,'Bearer '+key);
    let body=''; for await(const chunk of req){body+=chunk;assert(body.length<512000);}
    const b=JSON.parse(body);
    assert.equal(b.model,model); assert.equal(b.stream,true);
    assert(Number.isInteger(b.max_tokens??b.max_completion_tokens)&&(b.max_tokens??b.max_completion_tokens)<=budget);
    const request=makeRequest(b);
    relayResult=await receive(request);
    const answer=relayResult.content;
    res.writeHead(200,{'content-type':'text/event-stream'});
    const send=(choices,extra={})=>res.write('data: '+JSON.stringify({id:'chatcmpl-native-fixture',object:'chat.completion.chunk',created:1,model,choices,...extra})+'\n\n');
    send([{index:0,delta:{role:'assistant',content:''},finish_reason:null}]);
    send([{index:0,delta:{content:answer},finish_reason:null}]);
    send([{index:0,delta:{},finish_reason:'stop'}]);
    send([],{usage:relayResult.usage});
    res.end('data: [DONE]\n\n');
  } catch(e){faults.push(e.message);if(!res.headersSent)res.writeHead(400);res.end('fixture rejected');}
});
await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok);});
const overlay=join(root,'overlay.json');
try{
  await mkdir(cwd,{recursive:true}); await mkdir(root,{recursive:true});
  await mkdir(join(root,'home'));await mkdir(join(root,'dsh'));
  await writeFile(overlay,JSON.stringify([
    {id:'llm-deepseek',disabled:true},{id:'session-title-llm',disabled:true},
    {id:'agent-default-model',config:{provider:route,model}},
    {id:'llm-pi-ai',config:{providers:{[route]:{apiKeyEnv:'QUALIFICATION_API_KEY',api:'openai-completions',baseURL:'http://127.0.0.1:'+server.address().port+'/v1',retryPolicy:{mode:'normal',maxRetries:0},streamIdleTimeoutMs:live?150000:5000,models:[{id:model,contextWindow:32768,maxTokens:budget,input:['text'],reasoningEfforts:false}]}}}},
    {id:'session-persistence-jsonl',config:{root:store,compression:'none'}},
  ]));
  async function startRun(prompt,id,dir=cwd,reset=true){
    if(reset){count=0;faults=[];}
    const initialCount=count;
    const isolated=await mkdtemp(join(root,'process-'));
    await mkdir(join(isolated,'home'));await mkdir(join(isolated,'dsh'));
    const args=['--profile','headless','--patch',overlay,'--json','--approval-policy','never'];
    if(id)args.push('--session-id',id);
    args.push(prompt);
    const child=spawn(cli,args,{cwd:dir,env:{PATH:process.env.PATH,HOME:join(isolated,'home'),DSH_HOME:join(isolated,'dsh'),DSH_TELEMETRY_DISABLED:'1',NARB_DISABLE_NATIVE_CACHE:'1',CI:'true',QUALIFICATION_API_KEY:key},stdio:['ignore','pipe','pipe']});
    let out='',err='',over=false;
    const collect=(which,x)=>{if(which==='out')out+=x;else err+=x;if(out.length+err.length>1000000){over=true;child.kill('SIGKILL');}};
    child.stdout.on('data',x=>collect('out',x));child.stderr.on('data',x=>collect('err',x));
    let timed=false;const timer=setTimeout(()=>{timed=true;child.kill('SIGKILL');},live?180000:60000);
    const done=(async()=>{
      let status;try{status=await new Promise((ok,fail)=>{child.once('error',fail);child.once('close',(code,signal)=>ok({code,signal}));});}finally{clearTimeout(timer);}
      assert(!over&&!timed,'CLI resource bound');
      assert.deepEqual(faults,[],'loopback provider fixture');
      const events=out.trim().split('\n').filter(Boolean).map(JSON.parse);
      return {...status,events,err,count:count-initialCount};
    })();
    return {child,done};
  }
  async function run(prompt,id,dir=cwd,reset=true){return (await startRun(prompt,id,dir,reset)).done;}
  function completed(result,id){
    assert.equal(result.code,0,live?'live harness failed; raw traces suppressed':result.err.slice(0,1500));
    assert.equal(result.count,1);assert.equal(result.events[0].type,'session');
    const final=result.events.at(-1);
    assert.equal(final.type,'final');assert.equal(final.reason?.kind,'completed');
    assert.equal(final.text.trim(),canary);
    const actual=result.events[0].sessionId;assert(validId(actual));
    assert.equal(final.sessionId,actual);
    if(id)assert.equal(actual,id);
    return actual;
  }
  function verifyUsage(rows){
    const assistant=rows.filter(r=>r.type==='assistant/message'&&r.data?.message?.source?.provider===route&&r.data?.message?.source?.model===model);
    assert.equal(assistant.length,phase==='seed'?1:2,'unexpected durable assistant count');
    const usage=assistant.at(-1).data.usage;
    assert.equal(usage.inputTokens,relayResult.usage.prompt_tokens);
    assert.equal(usage.outputTokens,relayResult.usage.completion_tokens);
    return {inputTokens:usage.inputTokens,outputTokens:usage.outputTokens,chargeEvidence:relayResult.chargeEvidence,costStatus:relayResult.costStatus};
  }
  async function plain(name,max){
    const p=join(transfer,name), st=await lstat(p);
    assert(st.isFile()&&!st.isSymbolicLink()&&st.size>0&&st.size<=max,'unexpected checkpoint member');
    return readFile(p);
  }
  function verifyCheckpoint(manifest,bytes){
    assert.deepEqual(Object.keys(manifest).sort(),['format','lock','nativePath','revision','runId','runnerWitness','sessionId','sha256','size'].sort());
    assert.equal(manifest.format,1);assert.equal(manifest.lock,lock);
    assert.equal(manifest.revision,revision);assert.equal(manifest.runId,sourceRun);
    assert(/^[0-9a-f]{64}$/.test(manifest.runnerWitness));assert.notEqual(manifest.runnerWitness,runnerWitness);
    assert(validId(manifest.sessionId));assert.equal(manifest.nativePath,nativePath(manifest.sessionId));
    assert.equal(manifest.size,bytes.length);assert.equal(manifest.sha256,digest(bytes));
    checkLog(bytes,manifest.sessionId);
  }
  if(phase==='seed'){
    const id=completed(await run(seedPrompt));
    const path=nativePath(id), bytes=await readFile(join(store,path));
    const usage=verifyUsage(checkLog(bytes,id));
    assert.deepEqual(await readdir(transfer),[]);
    const manifest={format:1,lock,revision,runId,runnerWitness,sessionId:id,nativePath:path,sha256:digest(bytes),size:bytes.length};
    await writeFile(join(transfer,'session.jsonl'),bytes,{flag:'wx'});
    await writeFile(join(transfer,'manifest.json'),JSON.stringify(manifest)+'\n',{flag:'wx'});
    console.log(JSON.stringify({phase,id,bytes:bytes.length,sha256:manifest.sha256,runId,runnerWitness,requests:1,mode,...usage}));
  }else{
    assert.deepEqual((await readdir(transfer)).sort(),['manifest.json','session.jsonl']);
    const manifest=JSON.parse(await plain('manifest.json',8192)),bytes=await plain('session.jsonl',4*1024*1024);
    verifyCheckpoint(manifest,bytes);
    assert.throws(()=>verifyCheckpoint(manifest,Buffer.concat([bytes,Buffer.from('tamper')])));
    assert.throws(()=>verifyCheckpoint({...manifest,nativePath:'../../outside'},bytes));
    assert.throws(()=>verifyCheckpoint({...manifest,revision:'0'.repeat(40)},bytes));
    console.log('PASS: checkpoint digest, traversal and revision rejection');
    const dest=join(store,manifest.nativePath);
    await mkdir(join(dest,'..'),{recursive:true});await writeFile(dest,bytes,{flag:'wx'});
    completed(await run(resumePrompt,manifest.sessionId),manifest.sessionId);
    const after=await readFile(dest);const usage=verifyUsage(checkLog(after,manifest.sessionId));
    assert(after.length>bytes.length);assert.deepEqual(after.subarray(0,bytes.length),bytes,'committed prefix altered');
    console.log(JSON.stringify({phase,id:manifest.sessionId,sourceRun,runId,sourceRunner:manifest.runnerWitness,runnerWitness,requests:1,mode,priorHistoryReplayed:true,priorBytesPreserved:true,bytes:after.length,...usage}));
  }
}finally{server.closeAllConnections();await new Promise(ok=>server.close(ok));}
