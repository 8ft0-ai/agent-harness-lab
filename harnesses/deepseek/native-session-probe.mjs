// Offline native-session experiment. No live model, credentials or tool effects.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile,readdir,lstat} from 'node:fs/promises';
import {join} from 'node:path';

const [phase,revision,runId,runnerWitness,sourceRun=runId]=process.argv.slice(2);
assert(['seed','resume'].includes(phase));
assert(/^[0-9a-f]{40}$/.test(revision));
assert(/^[0-9]+$/.test(runId) && /^[0-9]+$/.test(sourceRun));
assert(/^[0-9a-f]{64}$/.test(runnerWitness));
const root='/tmp/native-qualification', cwd='/tmp/fixture', store=join(root,'sessions');
const transfer='/transfer', cli='/opt/dsh/node_modules/.bin/dsh';
const model='nvidia/nemotron-3.5-lightning-30b-a3b', route='qualification-native';
const key='synthetic-native-only', seedPrompt='Return exactly SESSION_CANARY_73C18. Do not use tools.';
const canary='SESSION_CANARY_73C18', resumePrompt='Repeat your previous answer exactly. Do not use tools.';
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
    assert(Number.isInteger(b.max_tokens??b.max_completion_tokens)&&(b.max_tokens??b.max_completion_tokens)<=128);
    const texts=b.messages.map(m=>({role:m.role,text:typeof m.content==='string'?m.content:m.content?.map(x=>x.text??'').join('\n')}));
    let answer=canary;
    if(phase==='seed'){
      assert(texts.some(m=>m.role==='user'&&m.text===seedPrompt));
      assert(!texts.some(m=>m.role==='assistant'));
    }else{
      const a=texts.findIndex(m=>m.role==='assistant'&&m.text===canary);
      const u=texts.findIndex(m=>m.role==='user'&&m.text===seedPrompt);
      const n=texts.findIndex(m=>m.role==='user'&&m.text===resumePrompt);
      assert(u>=0&&a>u&&n>a,'native prior user/assistant history absent or out of order');
      assert.equal(texts.filter(m=>m.role==='user'&&m.text===seedPrompt).length,1);
      assert.equal(texts.filter(m=>m.role==='assistant'&&m.text===canary).length,1);
      assert.equal(texts.filter(m=>m.role==='user'&&m.text===resumePrompt).length,1);
      answer=texts[a].text; // derived from replayed assistant history, not new prompt
    }
    res.writeHead(200,{'content-type':'text/event-stream'});
    const send=(choices,extra={})=>res.write('data: '+JSON.stringify({id:'chatcmpl-native-fixture',object:'chat.completion.chunk',created:1,model,choices,...extra})+'\n\n');
    send([{index:0,delta:{role:'assistant',content:''},finish_reason:null}]);
    send([{index:0,delta:{content:answer},finish_reason:null}]);
    send([{index:0,delta:{},finish_reason:'stop'}]);
    send([],{usage:{prompt_tokens:19,completion_tokens:6,total_tokens:25}});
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
    {id:'llm-pi-ai',config:{providers:{[route]:{apiKeyEnv:'QUALIFICATION_API_KEY',api:'openai-completions',baseURL:'http://127.0.0.1:'+server.address().port+'/v1',retryPolicy:{mode:'normal',maxRetries:0},streamIdleTimeoutMs:5000,models:[{id:model,contextWindow:32768,maxTokens:128,input:['text'],reasoningEfforts:false}]}}}},
    {id:'session-persistence-jsonl',config:{root:store,compression:'none'}},
  ]));
  async function run(prompt,id,dir=cwd){
    count=0;faults=[];
    const args=['--profile','headless','--patch',overlay,'--json','--approval-policy','never'];
    if(id)args.push('--session-id',id);
    args.push(prompt);
    const child=spawn(cli,args,{cwd:dir,env:{PATH:process.env.PATH,HOME:join(root,'home'),DSH_HOME:join(root,'dsh'),DSH_TELEMETRY_DISABLED:'1',NARB_DISABLE_NATIVE_CACHE:'1',CI:'true',QUALIFICATION_API_KEY:key},stdio:['ignore','pipe','pipe']});
    let out='',err='',over=false;
    const collect=(which,x)=>{if(which==='out')out+=x;else err+=x;if(out.length+err.length>1000000){over=true;child.kill('SIGKILL');}};
    child.stdout.on('data',x=>collect('out',x));child.stderr.on('data',x=>collect('err',x));
    let timed=false;const timer=setTimeout(()=>{timed=true;child.kill('SIGKILL');},90000);
    let code;try{code=await new Promise((ok,fail)=>{child.once('error',fail);child.once('close',ok);});}finally{clearTimeout(timer);}
    assert(!over&&!timed,'CLI resource bound');
    assert.deepEqual(faults,[],'loopback provider fixture');
    const events=out.trim().split('\n').filter(Boolean).map(JSON.parse);
    return {code,events,err,count};
  }
  function completed(result,id){
    assert.equal(result.code,0,result.err.slice(0,1500));
    assert.equal(result.count,1);assert.equal(result.events[0].type,'session');
    const final=result.events.at(-1);
    assert.equal(final.type,'final');assert.equal(final.reason?.kind,'completed');
    assert.equal(final.text.trim(),canary);
    const actual=result.events[0].sessionId;assert(validId(actual));
    assert.equal(final.sessionId,actual);
    if(id)assert.equal(actual,id);
    return actual;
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
    checkLog(bytes,id);
    assert.deepEqual(await readdir(transfer),[]);
    const manifest={format:1,lock,revision,runId,runnerWitness,sessionId:id,nativePath:path,sha256:digest(bytes),size:bytes.length};
    await writeFile(join(transfer,'session.jsonl'),bytes,{flag:'wx'});
    await writeFile(join(transfer,'manifest.json'),JSON.stringify(manifest)+'\n',{flag:'wx'});
    console.log(JSON.stringify({phase,id,bytes:bytes.length,sha256:manifest.sha256,runId,runnerWitness,requests:1}));
  }else{
    assert.deepEqual((await readdir(transfer)).sort(),['manifest.json','session.jsonl']);
    const manifest=JSON.parse(await plain('manifest.json',8192)),bytes=await plain('session.jsonl',4*1024*1024);
    verifyCheckpoint(manifest,bytes);
    assert.throws(()=>verifyCheckpoint(manifest,Buffer.concat([bytes,Buffer.from('tamper')])));
    assert.throws(()=>verifyCheckpoint({...manifest,nativePath:'../../outside'},bytes));
    assert.throws(()=>verifyCheckpoint({...manifest,revision:'0'.repeat(40)},bytes));
    console.log('PASS: checkpoint digest, traversal and revision rejection');
    const missing=await run(resumePrompt,'session-00000000-0000-4000-8000-000000000000');
    assert.equal(missing.code,1);assert.equal(missing.count,0);assert(/does not exist|not found/i.test(missing.err+JSON.stringify(missing.events)));
    const dest=join(store,manifest.nativePath);
    await mkdir(join(dest,'..'),{recursive:true});await writeFile(dest,bytes,{flag:'wx'});
    const other='/tmp/wrong-fixture';await mkdir(other);
    const wrong=await run(resumePrompt,manifest.sessionId,other);
    assert.equal(wrong.code,1);assert.equal(wrong.count,0);assert(/recorded in/i.test(wrong.err+JSON.stringify(wrong.events)));
    assert.deepEqual(await readFile(dest),bytes,'wrong-cwd attempt changed history');
    completed(await run(resumePrompt,manifest.sessionId),manifest.sessionId);
    const after=await readFile(dest);checkLog(after,manifest.sessionId);
    assert(after.length>bytes.length);assert.deepEqual(after.subarray(0,bytes.length),bytes,'committed prefix altered');
    console.log(JSON.stringify({phase,id:manifest.sessionId,sourceRun,runId,sourceRunner:manifest.runnerWitness,runnerWitness,distinctRuns:sourceRun!==runId,requests:1,priorHistoryReplayed:true,priorBytesPreserved:true,missingSessionRejected:true,wrongCwdRejected:true,bytes:after.length}));
  }
}finally{server.closeAllConnections();await new Promise(ok=>server.close(ok));}
