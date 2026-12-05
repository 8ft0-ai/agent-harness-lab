// Public synthetic qualification only: no external endpoint or real credentials.
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, writeFile, readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { performance } from 'node:perf_hooks';
import { createInterface } from 'node:readline';

const cli = '/opt/dsh/node_modules/.bin/dsh';
const model = 'nvidia/nemotron-3.5-lightning-30b-a3b';
const route = 'qualification-nvidia';
const fixtureKey = 'synthetic-loopback-only';
const marker = 'SYNTHETIC_PROVIDER_OK';
const prompt = 'Return exactly SYNTHETIC_PROVIDER_OK. Do not use tools.';
const budget = 128;

const args=process.argv.slice(2);
assert(args.length===0 || (args.length===1 && ['--cooperative-mock','--cooperative-live'].includes(args[0])), 'invalid mode');
const cooperative=args.length===1;
const live=args[0]==='--cooperative-live';
const requestId=live?'dsh-20261205-lightning-01':'dsh-cooperative-mock';
let relayResult;
let fixtureCwd;
function expectedReminder(cwd) {
  assert(/^\/tmp\/dsh-provider-[A-Za-z0-9]+\/fixture$/.test(cwd),'unexpected fixture directory');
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
function assertSyntheticHistory(messages,cwd) {
  const users=messages.filter(m=>m.role==='user');
  assert.equal(users.length,2,'expected prompt and generated reminder');
  assert.equal(users[0].content,prompt);
  assert.equal(users[1].content,expectedReminder(cwd),'unexpected reminder');
  assert.deepEqual(messages.slice(-2),users,'user messages must be last and ordered');
}
function testHistory() {
  const cwd='/tmp/dsh-provider-Ab1234/fixture';
  const system={role:'system',content:'synthetic system'};
  const user={role:'user',content:prompt};
  const reminder={role:'user',content:expectedReminder(cwd)};
  const messages=[system,user,reminder];
  assertSyntheticHistory(messages,cwd);
  for(const bad of [[system,user],[system,reminder,user],[system,user,user],[...messages,user],[system,user,{...reminder,content:reminder.content+'\nunexpected'}],[system,user,{...reminder,content:expectedReminder('/tmp/dsh-provider-Other/fixture')}],[user,system,reminder]])assert.throws(()=>assertSyntheticHistory(bad,cwd));
  assert.throws(()=>expectedReminder('/private/workspace'));
  console.log('PASS: synthetic reminder history, order, fixture binding and rejection checks');
}
if(args[0]==='--cooperative-mock')testHistory();

function makeRequest(body) {
  assert(Array.isArray(body.messages) && body.messages.length<=40);
  const messages=body.messages.map(m=>{
    assert(['system','user'].includes(m.role),'unexpected history role');
    const content=typeof m.content==='string'?m.content:
      (Array.isArray(m.content)&&m.content.every(x=>x.type==='text'&&typeof x.text==='string')?m.content.map(x=>x.text).join('\n'):null);
    assert(typeof content==='string' && Buffer.byteLength(JSON.stringify({role:m.role,content}))<=24000);
    return {role:m.role,content};
  });
  assertSyntheticHistory(messages,fixtureCwd);
  const request={request_id:requestId,model,messages,tools:[],max_output_tokens:body.max_tokens??body.max_completion_tokens,stream:false,retries:0,paid_fallback:false};
  assert(request.max_output_tokens>=1 && request.max_output_tokens<=budget);
  assert(Buffer.byteLength(JSON.stringify(request))<=96000);
  return request;
}
function validateReply(request,r) {
  assert(r && r.request_id===request.request_id,'response correlation');
  assert(r.model===model && r.reported_model===model && r.model_identity_status==='exact_identifier','model identity');
  assert.equal(r.finish_reason,'stop','provider finish');
  assert.equal(r.message?.role,'assistant');
  assert.equal(r.message?.content?.trim(),marker,'synthetic task result');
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
    const mock={request_id:request.request_id,model,reported_model:model,model_identity_status:'exact_identifier',message:{role:'assistant',content:marker},finish_reason:'stop',usage:{input_tokens:11,output_tokens:3,total_tokens:14},usage_status:'provider_reported',charge_evidence:'provider_reported_zero',cost_status:'unverified'};
    for(const bad of [{...mock,request_id:'other'},{...mock,reported_model:'other'},{...mock,usage_status:'incomplete'},{...mock,usage:{input_tokens:11,output_tokens:129,total_tokens:140}},{...mock,charge_evidence:'provider_reported_nonzero'}])assert.throws(()=>validateReply(request,bad));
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

let requests = [];
let faults = [];
let mode = 'success';
const server = createServer(async (req, res) => {
  let raw = '';
  try {
    for await (const part of req) {
      raw += part;
      if (raw.length > 512000) throw Error('request too large');
    }
    const body = JSON.parse(raw);
    requests.push({ method: req.method, path: req.url, model: body.model,
      auth: req.headers.authorization === 'Bearer ' + fixtureKey,
      streaming: body.stream, maxTokens: body.max_tokens ?? body.max_completion_tokens,
      usageRequested: body.stream_options?.include_usage === true });
    assert.equal(req.method, 'POST');
    assert.equal(req.url, '/v1/chat/completions');
    assert.equal(req.headers.authorization, 'Bearer ' + fixtureKey);
    assert.equal(body.model, model);
    assert.equal(body.stream, true);
    assert(Number.isInteger(body.max_tokens ?? body.max_completion_tokens));
    assert((body.max_tokens ?? body.max_completion_tokens) <= budget);
    assert(body.messages.some(m => m.role === 'user' && JSON.stringify(m.content).includes(prompt)));
    assert.equal(requests.length, 1, 'unexpected additional provider request');
    if (mode !== 'success') {
      res.writeHead(mode === 'unauthorised' ? 401 : 503, {'content-type':'application/json'});
      res.end(JSON.stringify({error:{message:'synthetic rejection',type:'qualification_error',code:mode}}));
      return;
    }
    const reply=cooperative?await receive(makeRequest(body)):{content:marker,usage:{prompt_tokens:11,completion_tokens:3,total_tokens:14}};
    if(cooperative)relayResult=reply;
    res.writeHead(200, {'content-type':'text/event-stream', 'cache-control':'no-cache'});
    const chunk = (choices, extra={}) => res.write('data: '+JSON.stringify({
      id:'chatcmpl-fixture',object:'chat.completion.chunk',created:1,model,choices,...extra
    })+'\n\n');
    chunk([{index:0,delta:{role:'assistant',content:''},finish_reason:null}]);
    chunk([{index:0,delta:{content:reply.content},finish_reason:null}]);
    chunk([{index:0,delta:{},finish_reason:'stop'}]);
    chunk([], {usage:reply.usage});
    res.end('data: [DONE]\n\n');
  } catch (e) {
    faults.push(e.message);
    if (!res.headersSent) res.writeHead(400, {'content-type':'application/json'});
    res.end(JSON.stringify({error:{message:'synthetic fixture mismatch'}}));
  }
});
await new Promise((resolve,reject) => {
  server.once('error',reject); server.listen(0,'127.0.0.1',resolve);
});
const endpoint = 'http://127.0.0.1:'+server.address().port+'/v1';

function patch(baseURL, api='openai-completions') {
  return [
    {id:'llm-deepseek',disabled:true},
    {id:'session-title-llm',disabled:true},
    {id:'agent-default-model',config:{provider:route,model}},
    {id:'llm-pi-ai',config:{providers:{[route]:{
      apiKeyEnv:'QUALIFICATION_API_KEY',api,baseURL,
      retryPolicy:{mode:'normal',maxRetries:0},streamIdleTimeoutMs:cooperative?150000:5000,
      models:[{id:model,contextWindow:32768,maxTokens:budget,input:['text'],reasoningEfforts:false}]
    }}}}
  ];
}

async function run(label,{key=true,api,baseURL=endpoint}={}) {
  const dir=await mkdtemp('/tmp/dsh-provider-');
  const home=join(dir,'home'), dsh=join(dir,'dsh'), cwd=join(dir,'fixture');
  await Promise.all([mkdir(home),mkdir(dsh),mkdir(cwd)]);
  fixtureCwd=cwd;
  const overlay=join(dir,'provider.yml');
  // JSON is a valid YAML 1.2 document; no executable configuration tags.
  await writeFile(overlay,JSON.stringify([...patch(baseURL,api),
    {id:'session-persistence-jsonl',config:{root:join(dir,'sessions'),compression:'none'}}]));
  const env={PATH:process.env.PATH,HOME:home,DSH_HOME:dsh,DSH_TELEMETRY_DISABLED:'1',
    NARB_DISABLE_NATIVE_CACHE:'1',CI:'true'};
  if(key)env.QUALIFICATION_API_KEY=fixtureKey;
  requests=[];faults=[];
  const started=performance.now();
  const child=spawn(cli,['--profile','headless','--patch',overlay,'--json','--approval-policy','never',prompt],
    {cwd,env,stdio:['ignore','pipe','pipe']});
  let stdout='',stderr='',timedOut=false,overflow=false;
  const collect=(which,buf)=>{
    if(which==='out')stdout+=buf;else stderr+=buf;
    if(stdout.length+stderr.length>1000000){overflow=true;child.kill('SIGKILL');}
  };
  child.stdout.on('data',x=>collect('out',x));child.stderr.on('data',x=>collect('err',x));
  const timer=setTimeout(()=>{timedOut=true;child.kill('SIGKILL');},cooperative?180000:60000);
  let status;
  try {status=await new Promise((resolve,reject)=>{
    child.once('error',reject);child.once('close',(code,signal)=>resolve({code,signal}));
  });}finally{clearTimeout(timer);}
  const result={label,...status,elapsedMs:Math.round(performance.now()-started),
    timedOut,overflow,requests:[...requests],faults:[...faults]};
  console.log(JSON.stringify(result));
  assert(!overflow,'output exceeded bound');
  assert(!timedOut,'process exceeded bound');
  assert.equal(faults.length,0,'mock request mismatch');
  return {result,stdout,stderr,dir};
}
async function files(dir){
  const out=[];
  for(const e of await readdir(dir,{withFileTypes:true})){
    const p=join(dir,e.name);if(e.isDirectory())out.push(...await files(p));
    else if(e.isFile() && p.endsWith('.jsonl'))out.push(p);
  }return out;
}
try {
  const ok=await run('success');
  if(ok.result.code!==0)throw Error(live?'stock CLI failed (raw live traces suppressed)':'stock CLI failed: '+ok.stderr.slice(0,4000)+' '+ok.stdout.slice(0,4000));
  assert.equal(ok.result.requests.length,1);
  const events=ok.stdout.trim().split('\n').map(l=>JSON.parse(l));
  assert.equal(events[0].type,'session');
  const final=events.at(-1);
  assert.equal(final.type,'final');
  assert.equal(final.reason?.kind,'completed');
  assert.equal(final.text.trim(),marker);
  const records=[];
  for(const f of await files(join(ok.dir,'sessions'))){
    const raw=await readFile(f,'utf8');
    assert(!raw.includes(fixtureKey),'credential persisted in session log');
    for(const l of raw.split('\n').filter(Boolean))records.push(JSON.parse(l));
  }
  const expectedUsage=relayResult?.usage??{prompt_tokens:11,completion_tokens:3,total_tokens:14};
  const assistant=records.find(r=>r.type==='assistant/message' &&
    r.data?.message?.source?.provider===route && r.data?.message?.source?.model===model &&
    r.data?.usage?.inputTokens===expectedUsage.prompt_tokens && r.data?.usage?.outputTokens===expectedUsage.completion_tokens);
  assert(assistant,'durable exact model identity and token usage not found');
  console.log(JSON.stringify({verified:'durable-model-and-usage',route,model,inputTokens:expectedUsage.prompt_tokens,outputTokens:expectedUsage.completion_tokens,synthetic:!live,cooperative,chargeEvidence:relayResult?.chargeEvidence,costStatus:relayResult?.costStatus}));
  if(cooperative){
    console.log(live?'PASS: stock harness completed via mediated provider reply.':'PASS: cooperative relay mock and rejection checks; no hosted inference.');
  }else{
  mode='unauthorised';
  const missing=await run('missing-credential',{key:false});
  assert.equal(missing.result.code,1);
  assert.equal(missing.result.requests.length,0);
  assert(/MISSING_CREDENTIAL/.test(missing.stderr+missing.stdout));
  const denied=await run('provider-401');
  assert.equal(denied.result.code,1);
  assert.equal(denied.result.requests.length,1);
  mode='unavailable';
  const unavailable=await run('provider-503');
  assert.equal(unavailable.result.code,1);
  assert.equal(unavailable.result.requests.length,1);
  const invalid=await run('invalid-protocol',{api:'invalid-qualification-protocol'});
  assert.equal(invalid.result.code,1);
  assert.equal(invalid.result.requests.length,0);
  console.log('PASS: offline stock provider contract; no hosted inference performed.');
  }
} finally {
  server.closeAllConnections();
  await new Promise(resolve=>server.close(resolve));
}
