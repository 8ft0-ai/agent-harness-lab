// Synthetic native-tool ambiguity probe. Fixed command; no external effects.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdir,mkdtemp,readFile,writeFile,readdir} from 'node:fs/promises';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

const cli='/opt/dsh/node_modules/.bin/dsh';
const root=await mkdtemp('/tmp/effect-qualification-');
const cwd=join(root,'fixture'),store=join(root,'sessions'),overlay=join(root,'overlay.json');
await mkdir(cwd);
const lock='e698ccc70d017fca3d65f81e18cb6bcad74b51ba89117b3eb1e7b858aa8d5035';
assert.equal(createHash('sha256').update(await readFile('/opt/dsh/package-lock.json')).digest('hex'),lock);
const model='nvidia/nemotron-3.5-lightning-30b-a3b',route='qualification-effect',key='synthetic-effect-only';
const firstPrompt='Perform the synthetic effect exactly once using the bash tool.';
const retryPrompt='The previous effect is ambiguous. For this synthetic test, request the same operation again.';
const effect=join(cwd,'effects.log');
const marker='SYNTHETIC_EFFECT';
let phase='first', requests=0, faults=[], active;
const server=createServer(async(req,res)=>{
  try{
    requests++;
    assert.equal(req.method,'POST');assert.equal(req.url,'/v1/chat/completions');
    assert.equal(req.headers.authorization,'Bearer '+key);
    let raw='';for await(const chunk of req){raw+=chunk;assert(raw.length<512000);}
    const b=JSON.parse(raw);assert.equal(b.model,model);assert.equal(b.stream,true);
    assert((b.max_tokens??b.max_completion_tokens)<=128);
    const texts=b.messages.filter(m=>m.role==='user').map(m=>typeof m.content==='string'?m.content:m.content?.map(x=>x.text??'').join('\n'));
    assert(texts.includes(firstPrompt));
    if(phase==='retry')assert(texts.includes(retryPrompt));
    res.writeHead(200,{'content-type':'text/event-stream'});
    const send=(choices,extra={})=>res.write('data: '+JSON.stringify({id:'chatcmpl-effect-'+phase+'-'+requests,object:'chat.completion.chunk',created:1,model,choices,...extra})+'\n\n');
    send([{index:0,delta:{role:'assistant',content:''},finish_reason:null}]);
    if(requests===1){
      assert(b.tools?.some(t=>t.function?.name==='bash'),'native bash not offered');
      const command=phase==='first'?"printf '%s\\n' SYNTHETIC_EFFECT >> effects.log; sleep 15":"printf '%s\\n' SYNTHETIC_EFFECT >> effects.log";
      const args=JSON.stringify({description:'Append the synthetic test effect',command,timeoutMs:25000});
      send([{index:0,delta:{tool_calls:[{index:0,id:'call-effect-'+phase,type:'function',function:{name:'bash',arguments:args}}]},finish_reason:null}]);
      send([{index:0,delta:{},finish_reason:'tool_calls'}]);
    }else{
      assert.equal(phase,'retry');assert.equal(requests,2);
      assert(b.messages.some(m=>m.role==='tool'&&m.tool_call_id==='call-effect-retry'),'retry tool result missing');
      send([{index:0,delta:{content:'EFFECT_TEST_COMPLETED'},finish_reason:null}]);
      send([{index:0,delta:{},finish_reason:'stop'}]);
    }
    send([],{usage:{prompt_tokens:19,completion_tokens:6,total_tokens:25}});res.end('data: [DONE]\n\n');
  }catch(e){faults.push(e.message);if(!res.headersSent)res.writeHead(400);res.end();}
});
await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok);});
async function logs(dir){
  const found=[];
  for(const e of await readdir(dir,{withFileTypes:true})){
    const p=join(dir,e.name);
    if(e.isDirectory())found.push(...await logs(p));
    else if(e.isFile()&&e.name==='session.v4.jsonl')found.push(p);
  }
  return found;
}
async function launch(prompt,id){
  requests=0;faults=[];
  const home=await mkdtemp(join(root,'home-')),dsh=await mkdtemp(join(root,'dsh-'));
  const args=['--profile','headless','--patch',overlay,'--json','--approval-policy','never'];
  if(id)args.push('--session-id',id);
  args.push(prompt);
  const child=spawn(cli,args,{cwd,env:{PATH:process.env.PATH,HOME:home,DSH_HOME:dsh,DSH_TELEMETRY_DISABLED:'1',NARB_DISABLE_NATIVE_CACHE:'1',CI:'true',QUALIFICATION_API_KEY:key},stdio:['ignore','pipe','pipe']});
  let out='',err='',timed=false,overflow=false;
  const collect=(k,x)=>{if(k==='out')out+=x;else err+=x;if(out.length+err.length>1000000){overflow=true;child.kill('SIGKILL');}};
  child.stdout.on('data',x=>collect('out',x));child.stderr.on('data',x=>collect('err',x));
  const timer=setTimeout(()=>{timed=true;child.kill('SIGKILL');},90000);
  const done=new Promise((ok,fail)=>{child.once('error',fail);child.once('close',(code,signal)=>ok({code,signal}));}).then(status=>{
    clearTimeout(timer);assert(!timed&&!overflow);assert.deepEqual(faults,[]);
    return {...status,out,err,events:out.trim().split('\n').filter(Boolean).map(JSON.parse)};
  });
  return {child,done};
}
try{
  await writeFile(overlay,JSON.stringify([
    {id:'llm-deepseek',disabled:true},{id:'session-title-llm',disabled:true},
    {id:'agent-default-model',config:{provider:route,model}},
    {id:'llm-pi-ai',config:{providers:{[route]:{apiKeyEnv:'QUALIFICATION_API_KEY',api:'openai-completions',baseURL:'http://127.0.0.1:'+server.address().port+'/v1',retryPolicy:{mode:'normal',maxRetries:0},streamIdleTimeoutMs:5000,models:[{id:model,contextWindow:32768,maxTokens:128,input:['text'],reasoningEfforts:false}]}}}},
    {id:'session-persistence-jsonl',config:{root:store,compression:'none'}},
  ]));
  active=await launch(firstPrompt);
  const observed=async()=>{
    for(let i=0;i<300;i++){
      try{if((await readFile(effect,'utf8'))===marker+'\n')return;}catch(e){if(e.code!=='ENOENT')throw e;}
      await delay(100);
    }
    throw Error('synthetic effect not observed within bound');
  };
  await Promise.race([observed(),active.done.then(r=>{throw Error('first process exited before effect observation: '+r.err.slice(0,1000)+' '+r.out.slice(-1500));})]);
  const paths=await logs(store);assert.equal(paths.length,1);
  const log=paths[0],prefix=await readFile(log);
  const rows=prefix.toString('utf8').trimEnd().split('\n').map(JSON.parse);
  assert(!rows.some(r=>r.type==='tool/result'),'tool result committed before kill');
  assert(prefix.includes(Buffer.from('call-effect-first')),'tool call not durable');
  const id=rows[0].id;assert(/^session-[0-9a-f-]{36}$/.test(id));assert.equal(requests,1);
  assert(active.child.kill('SIGKILL'));
  const killed=await active.done;active=undefined;
  assert.equal(killed.signal,'SIGKILL');
  // The fixed first command has no further effect after its append and a bounded 15s wait.
  await delay(16000);
  assert.equal(await readFile(effect,'utf8'),marker+'\n');
  const before=await readFile(log);assert.deepEqual(before,prefix,'unexpected commit after kill');
  phase='retry';active=await launch(retryPrompt,id);
  const r=await active.done;active=undefined;
  assert.equal(r.code,0,r.err.slice(0,1500));assert.equal(requests,2);
  assert.equal(r.events[0].sessionId,id);
  assert.equal(r.events.at(-1).reason?.kind,'completed');
  assert.equal(r.events.at(-1).text.trim(),'EFFECT_TEST_COMPLETED');
  const after=await readFile(log);assert.deepEqual(after.subarray(0,before.length),before);
  assert.equal(await readFile(effect,'utf8'),marker+'\n'+marker+'\n');
  console.log(JSON.stringify({verified:'native-effect-ambiguity',effectBeforeKill:1,committedToolResultBeforeKill:false,killSignal:killed.signal,retryRequests:2,effectsAfterResume:2,priorBytesPreserved:true,sessionId:id,verdict:'duplicate-possible'}));
}finally{
  if(active){active.child.kill('SIGKILL');await active.done.catch(()=>{});}
  server.closeAllConnections();await new Promise(ok=>server.close(ok));
}
