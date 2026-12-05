// Public synthetic qualification only: no external endpoint or real credentials.
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, writeFile, readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { performance } from 'node:perf_hooks';

const cli = '/opt/dsh/node_modules/.bin/dsh';
const model = 'nvidia/nemotron-3.5-lightning-30b-a3b';
const route = 'qualification-nvidia';
const fixtureKey = 'synthetic-loopback-only';
const marker = 'SYNTHETIC_PROVIDER_OK';
const prompt = 'Return exactly SYNTHETIC_PROVIDER_OK. Do not use tools.';
const budget = 128;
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
    res.writeHead(200, {'content-type':'text/event-stream', 'cache-control':'no-cache'});
    const chunk = (choices, extra={}) => res.write('data: '+JSON.stringify({
      id:'chatcmpl-fixture',object:'chat.completion.chunk',created:1,model,choices,...extra
    })+'\n\n');
    chunk([{index:0,delta:{role:'assistant',content:''},finish_reason:null}]);
    chunk([{index:0,delta:{content:marker},finish_reason:null}]);
    chunk([{index:0,delta:{},finish_reason:'stop'}]);
    chunk([], {usage:{prompt_tokens:11,completion_tokens:3,total_tokens:14}});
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
      retryPolicy:{mode:'normal',maxRetries:0},streamIdleTimeoutMs:5000,
      models:[{id:model,contextWindow:32768,maxTokens:budget,input:['text'],reasoningEfforts:false}]
    }}}}
  ];
}

async function run(label,{key=true,api,baseURL=endpoint}={}) {
  const dir=await mkdtemp('/tmp/dsh-provider-');
  const home=join(dir,'home'), dsh=join(dir,'dsh'), cwd=join(dir,'fixture');
  await Promise.all([mkdir(home),mkdir(dsh),mkdir(cwd)]);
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
  const timer=setTimeout(()=>{timedOut=true;child.kill('SIGKILL');},60000);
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
  if(ok.result.code!==0)throw Error('stock CLI failed: '+ok.stderr.slice(0,4000)+' '+ok.stdout.slice(0,4000));
  assert.equal(ok.result.requests.length,1);
  const events=ok.stdout.trim().split('\n').map(l=>JSON.parse(l));
  assert.equal(events[0].type,'session');
  const final=events.at(-1);
  assert.equal(final.type,'final');
  assert.equal(final.reason?.kind,'completed');
  assert(JSON.stringify(final).includes(marker));
  const records=[];
  for(const f of await files(join(ok.dir,'sessions'))){
    const raw=await readFile(f,'utf8');
    assert(!raw.includes(fixtureKey),'credential persisted in session log');
    for(const l of raw.split('\n').filter(Boolean))records.push(JSON.parse(l));
  }
  const assistant=records.find(r=>r.type==='assistant/message' &&
    r.data?.message?.source?.provider===route && r.data?.message?.source?.model===model &&
    r.data?.usage?.inputTokens===11 && r.data?.usage?.outputTokens===3);
  assert(assistant,'durable exact model identity and token usage not found');
  console.log(JSON.stringify({verified:'durable-model-and-usage',route,model,inputTokens:11,outputTokens:3,synthetic:true}));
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
} finally {
  server.closeAllConnections();
  await new Promise(resolve=>server.close(resolve));
}
