import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {mkdtemp,mkdir,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';

// Actual pinned Pi; all provider responses are scripted local fixtures.
const cli='/opt/pi/node_modules/.bin/pi';
const prompt='Synthetic inventory: bins contain 8, 13 and 21 units. Verify the sum with verify_total, revise if rejected, then report the verified total.';
const resumePrompt='Explicit recovery: continue the synthetic inventory task using the prior verification result.';
const answer='verified total: 42';
const wrongId='call_fixture_wrong', rightId='call_fixture_right';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const sha=b=>createHash('sha256').update(b).digest('hex');
const extensionSource='import { Type } from "typebox";\n'
  +'import { writeFileSync } from "node:fs";\n'
  +'import { join } from "node:path";\n'
  +'export default function(pi) {\n'
  +'  pi.on("session_start", (_event,ctx) => { writeFileSync(join(ctx.cwd,"extension-marker"),"loaded",{flag:"wx"}); });\n'
  +'  pi.registerTool({name:"verify_total",label:"Verify fixture total",description:"Independently verify a proposed total against the fixed synthetic inventory. No external effects.",parameters:Type.Object({total:Type.Integer({minimum:0,maximum:1000})},{additionalProperties:false}),\n'
  +'    async execute(_id,params) {\n'
  +'      if(!Number.isInteger(params.total)||params.total<0||params.total>1000) throw Error("invalid total");\n'
  +'      const accepted=params.total===[8,13,21].reduce((a,b)=>a+b,0);\n'
  +'      return {content:[{type:"text",text:accepted?"accepted":"rejected"}],details:{accepted}};\n'
  +'    }\n'
  +'  });\n'
  +'}\n';
function rows(bytes){return bytes.toString('utf8').trimEnd().split('\n').map(JSON.parse);}
function hasResult(bytes,id,text){return rows(bytes).some(r=>r.type==='message'&&r.message?.role==='toolResult'&&r.message.toolCallId===id&&JSON.stringify(r.message.content).includes(text));}
// Validate the complete ledgers, not a filtered subset of matching usage.
const expectedUsage={prompt_tokens:23,completion_tokens:7,total_tokens:30};
// Only the raw token fields are provider-reported. The pinned adapter's
// remaining native accounting fields reflect this fixture's zero-cost,
// no-cache, no-reasoning configuration, not provider billing.
function nativeUsage(raw){
  return {input:raw.prompt_tokens,output:raw.completion_tokens,
    cacheRead:0,cacheWrite:0,reasoning:0,totalTokens:raw.total_tokens,
    cost:{input:0,output:0,cacheRead:0,cacheWrite:0,total:0,totalFromProvider:false}};
}
function requirePrefix(committed,observed,phase) {
  assert.ok(committed.length>0 && observed.length>=committed.length &&
    observed.subarray(0,committed.length).equals(committed),
    phase+': committed history missing or altered');
}
function requireTerminated(committed,observed) {
  requirePrefix(committed,observed,'termination');
  assert.equal(observed.length,committed.length,'termination: unexpected history append');
}
function reconcile(requests,records,recover) {
  const kinds=recover?['tool','held','tool','answer']:['tool','tool','answer'];
  assert.equal(requests.length,kinds.length,'provider request count mismatch');
  for(const [i,r] of requests.entries()){
    assert.equal(r.index,i,'provider request index mismatch');
    assert.equal(r.kind,kinds[i],'provider request kind mismatch');
    if(r.kind==='held')assert.equal(r.usage,null,'unsettled request usage imputed');
    else assert.deepEqual(r.usage,expectedUsage,'provider usage mismatch');
  }
  const settled=requests.filter(r=>r.kind!=='held');
  const native=records.filter(r=>r.type==='message'&&r.message?.role==='assistant').map(r=>r.message);
  assert.equal(native.length,settled.length,'native assistant record count mismatch');
  const matches=native.map((m,i)=>{
    const receipt=settled[i];
    assert.equal(m.provider,'fixture','native provider mismatch');
    assert.equal(m.model,'fixture-model','native model mismatch');
    assert.equal(m.stopReason,receipt.kind==='tool'?'toolUse':'stop','native stop reason mismatch');
    if(receipt.kind==='tool'){
      const expectedId=i===0?wrongId:rightId;
      const calls=m.content.filter(c=>c.type==='toolCall');
      assert.equal(calls.length,1,'native tool call count mismatch');
      assert.equal(calls[0].id,expectedId,'native tool call identity mismatch');
      assert.equal(calls[0].name,'verify_total','native tool name mismatch');
      assert.deepEqual(calls[0].arguments,{total:i===0?41:42},'native tool arguments mismatch');
    }else assert.ok(JSON.stringify(m.content).includes(answer),'native answer mismatch');
    assert.deepEqual(m.usage,nativeUsage(receipt.usage),'native usage mismatch');
    return {requestIndex:receipt.index,kind:receipt.kind,nativeUsage:m.usage};
  });
  return {matches,knownSyntheticInput:matches.reduce((n,m)=>n+m.nativeUsage.input,0),
    knownSyntheticOutput:matches.reduce((n,m)=>n+m.nativeUsage.output,0),
    knownSyntheticTotal:matches.reduce((n,m)=>n+m.nativeUsage.totalTokens,0),
    unsettledRequests:requests.filter(r=>r.kind==='held').length};
}
function negative(name,reason,fn){
  assert.throws(fn,e=>e?.code==='ERR_ASSERTION'&&e.message.includes(reason),
    'negative control did not reject for intended reason: '+name);
  return {name,status:'PASS',rejectedFor:reason};
}
async function arm(recover) {
  const start=performance.now();
  const root=await mkdtemp(join(tmpdir(),'pi-bounded-'));
  const cwd=join(root,'workspace'), sessions=join(root,'sessions');
  await mkdir(cwd);await mkdir(sessions);
  const requests=[], errors=[];
  const limit=recover?4:3;
  let active,held;
  const server=createServer(async(req,res)=>{
    const n=requests.length;
    const receipt={index:n,kind:'unsettled',usage:null};
    requests.push(receipt);
    try {
      assert.ok(n<limit,'unexpected extra request');
      assert.equal(req.method,'POST');assert.equal(req.url,'/v1/chat/completions');
      let body='';for await(const chunk of req){body+=chunk;assert.ok(body.length<200000);}
      const data=JSON.parse(body);
      assert.equal(data.model,'fixture-model');assert.equal(data.stream,true);
      assert.deepEqual(data.tools?.map(t=>t.function.name),['verify_total']);
      const messages=data.messages.filter(m=>m.role!=='system');
      const users=messages.filter(m=>m.role==='user').map(m=>JSON.stringify(m.content)).join('\n');
      assert.ok(users.includes(prompt));
      if(n>0) {
        const prior=messages.find(m=>m.role==='tool'&&m.tool_call_id===wrongId);
        assert.ok(prior&&JSON.stringify(prior.content).includes('rejected'),'wrong result missing');
      }
      if(recover&&n>=2)assert.ok(users.includes(resumePrompt));
      if(recover&&n===1){receipt.kind='held';held=res;return;}
      const final=n===limit-1;
      if(final){
        const prior=messages.find(m=>m.role==='tool'&&m.tool_call_id===rightId);
        assert.ok(prior&&JSON.stringify(prior.content).includes('accepted'),'correct result missing');
      }
      receipt.kind=final?'answer':'tool';
      res.writeHead(200,{'Content-Type':'text/event-stream'});
      const base={id:'fixture-'+n,object:'chat.completion.chunk',created:1,model:'fixture-model'};
      const send=x=>res.write('data: '+JSON.stringify({...base,...x})+'\n\n');
      if(!final){
        const id=n===0?wrongId:rightId,total=n===0?41:42;
        send({choices:[{index:0,delta:{role:'assistant',tool_calls:[{index:0,id,type:'function',function:{name:'verify_total',arguments:JSON.stringify({total})}}]},finish_reason:null}]});
        send({choices:[{index:0,delta:{},finish_reason:'tool_calls'}]});
      }else{
        send({choices:[{index:0,delta:{role:'assistant',content:answer},finish_reason:null}]});
        send({choices:[{index:0,delta:{},finish_reason:'stop'}]});
      }
      receipt.usage=structuredClone(expectedUsage);
      send({choices:[],usage:receipt.usage});
      res.end('data: [DONE]\n\n');
    }catch(e){
      errors.push(String(e));
      if(!res.headersSent)res.writeHead(400);
      res.end('fixture rejected request');
      active?.kill('SIGKILL');
    }
  });
  await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok)});
  async function run(label,message,existing,interrupt=false,committed){
    const home=join(root,label),agent=join(home,'agent'),extension=join(home,'fixture.ts');
    await mkdir(agent,{recursive:true});
    await rm(join(cwd,'extension-marker'),{force:true});
    await writeFile(extension,extensionSource,{flag:'wx'});
    await writeFile(join(agent,'models.json'),JSON.stringify({providers:{fixture:{baseUrl:'http://127.0.0.1:'+server.address().port+'/v1',api:'openai-completions',apiKey:'synthetic-only',models:[{id:'fixture-model',name:'Fixture',reasoning:false,input:['text'],contextWindow:8192,maxTokens:128,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}]}}}));
    const args=['--mode','rpc','--provider','fixture','--model','fixture-model','--thinking','off','--no-builtin-tools','--no-mcp','--no-extensions','--no-skills','--no-prompt-templates','--no-context-files','--no-approve','--extension',extension,'--session-dir',sessions];
    if(existing)args.push('--session',existing);
    const child=spawn(cli,args,{cwd,env:{PATH:'/usr/local/bin:/usr/bin:/bin',HOME:home,PI_CODING_AGENT_DIR:agent,PI_OFFLINE:'1',CI:'true'},stdio:['pipe','pipe','pipe']});
    active=child;
    let stderr='',fault;const events=[];
    child.stderr.on('data',d=>{stderr=(stderr+d).slice(-3000)});
    const lines=createInterface({input:child.stdout});
    lines.on('line',line=>{try{assert.ok(events.length<1000);events.push(JSON.parse(line));}catch(e){fault=e;child.kill('SIGKILL');}});
    const exit=new Promise((ok,fail)=>{child.once('error',fail);child.once('exit',(code,signal)=>ok({code,signal}))});
    async function wait(predicate){
      const deadline=Date.now()+30000;
      while(Date.now()<deadline){
        if(fault)throw fault;
        const found=events.find(predicate);if(found)return found;
        if(errors.length)throw Error(errors.join('; '));
        if(child.exitCode!==null||child.signalCode!==null)throw Error('Pi exited: '+stderr);
        await delay(20);
      }
      throw Error('RPC timeout: '+stderr);
    }
    async function rpc(type,extra={},suffix=''){
      const id=label+'-'+type+suffix;
      child.stdin.write(JSON.stringify({id,type,...extra})+'\n');
      const e=await wait(e=>e.type==='response'&&e.id===id);
      assert.equal(e.success,true,JSON.stringify(e));return e.data;
    }
    async function boundedExit(){
      let timer;try{return await Promise.race([exit,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('exit timeout')),5000)})]);}finally{clearTimeout(timer);}
    }
    try{
      const before=await rpc('get_state');
      assert.equal(await readFile(join(cwd,'extension-marker'),'utf8'),'loaded');
      if(committed){
        assert.equal(resolve(before.sessionFile),resolve(existing));
        requirePrefix(committed,await readFile(before.sessionFile),'restored before prompt');
      }
      await rpc('prompt',{message});
      if(interrupt){
        const deadline=Date.now()+15000;
        while(!held&&Date.now()<deadline){
          if(fault||errors.length||child.exitCode!==null||child.signalCode!==null)throw Error('interruption precondition failed: '+stderr);
          await delay(20);
        }
        assert.ok(held,'second request never reached held state');
        assert.ok(!events.some(e=>e.type==='agent_end'));
        assert.equal(requests.length,2);
        const bytes=await readFile(before.sessionFile);
        assert.ok(hasResult(bytes,wrongId,'rejected'),'prior verification not durable');
        assert.ok(child.kill('SIGKILL'));assert.equal((await boundedExit()).signal,'SIGKILL');
        const terminatedBytes=await readFile(before.sessionFile);
        requireTerminated(bytes,terminatedBytes);
        held.destroy();
        return {id:before.sessionId,file:before.sessionFile,bytes,terminatedBytes};
      }
      await wait(e=>e.type==='agent_end');
      const state=await rpc('get_state',{},'-final');
      const history=await rpc('get_messages');
      const last=history.messages.filter(m=>m.role==='assistant').at(-1);
      assert.equal(last.stopReason,'stop');assert.ok(JSON.stringify(last.content).includes(answer));
      assert.equal(last.usage.input,23);assert.equal(last.usage.output,7);
      assert.equal(state.sessionId,before.sessionId);
      child.stdin.end();assert.equal((await boundedExit()).code,0,stderr);
      return {id:state.sessionId,file:state.sessionFile,bytes:await readFile(state.sessionFile)};
    }finally{
      if(child.exitCode===null&&child.signalCode===null)child.kill('SIGKILL');
      await boundedExit();active=undefined;lines.close();
    }
  }
  try{
    let prior,completed;
    if(recover){
      prior=await run('interrupted',prompt,undefined,true);
      completed=await run('recovered',resumePrompt,prior.file,false,prior.bytes);
      assert.equal(completed.id,prior.id);assert.equal(resolve(completed.file),resolve(prior.file));
      assert.ok(completed.bytes.length>prior.bytes.length);
      requirePrefix(prior.bytes,completed.bytes,'restoration');
    }else completed=await run('normal',prompt);
    assert.ok(hasResult(completed.bytes,wrongId,'rejected'));
    assert.ok(hasResult(completed.bytes,rightId,'accepted'));
    assert.equal(requests.length,limit);assert.deepEqual(errors,[]);
    const ledger=structuredClone(requests),records=rows(completed.bytes);
    const accounting=reconcile(ledger,records,recover);
    const controls=[];
    const assistantIndex=records.findIndex(r=>r.type==='message'&&r.message?.role==='assistant');
    const changeRecords=fn=>{const copy=structuredClone(records);fn(copy);return copy;};
    controls.push(negative('missing assistant','native assistant record count mismatch',()=>
      reconcile(ledger,changeRecords(r=>r.splice(assistantIndex,1)),recover)));
    controls.push(negative('extra assistant','native assistant record count mismatch',()=>
      reconcile(ledger,changeRecords(r=>r.push(structuredClone(r[assistantIndex]))),recover)));
    controls.push(negative('extra mismatched assistant','native assistant record count mismatch',()=>
      reconcile(ledger,changeRecords(r=>{
        const extra=structuredClone(r[assistantIndex]);extra.message.usage.input=0;r.push(extra);
      }),recover)));
    controls.push(negative('missing usage','native usage mismatch',()=>
      reconcile(ledger,changeRecords(r=>delete r[assistantIndex].message.usage),recover)));
    controls.push(negative('altered usage','native usage mismatch',()=>
      reconcile(ledger,changeRecords(r=>r[assistantIndex].message.usage.output++),recover)));
    controls.push(negative('unexpected usage field','native usage mismatch',()=>
      reconcile(ledger,changeRecords(r=>r[assistantIndex].message.usage.unexpected=0),recover)));
    controls.push(negative('altered provider usage','provider usage mismatch',()=>{
      const copy=structuredClone(ledger);copy[0].usage.prompt_tokens++;reconcile(copy,records,recover);
    }));
    if(prior){
      const altered=Buffer.from(prior.bytes);altered[0]^=1;
      const truncated=prior.bytes.subarray(0,prior.bytes.length-1);
      controls.push(negative('missing history at termination','termination: committed history missing or altered',()=>
        requireTerminated(prior.bytes,truncated)));
      controls.push(negative('altered history at termination','termination: committed history missing or altered',()=>
        requireTerminated(prior.bytes,altered)));
      controls.push(negative('missing history at restoration','restoration: committed history missing or altered',()=>
        requirePrefix(prior.bytes,truncated,'restoration')));
      const alteredFinal=Buffer.from(completed.bytes);alteredFinal[0]^=1;
      controls.push(negative('altered history at restoration','restoration: committed history missing or altered',()=>
        requirePrefix(prior.bytes,alteredFinal,'restoration')));
      controls.push(negative('imputed held usage','unsettled request usage imputed',()=>{
        const copy=structuredClone(ledger);copy[1].usage=structuredClone(expectedUsage);reconcile(copy,records,recover);
      }));
    }
    // Exercise the actual loopback request gate after the positive arm has ended.
    // The intentional extra request is recorded separately, never counted as a positive-arm reply.
    const extra=await fetch('http://127.0.0.1:'+server.address().port+'/v1/chat/completions',
      {method:'POST',body:'{}',signal:AbortSignal.timeout(5000)});
    assert.equal(extra.status,400);
    assert.equal(await extra.text(),'fixture rejected request');
    assert.equal(requests.length,limit+1);
    assert.equal(errors.length,1);
    assert.ok(errors[0].includes('unexpected extra request'),errors[0]);
    assert.deepEqual(requests.at(-1),{index:limit,kind:'unsettled',usage:null});
    controls.push({name:'unexpected extra HTTP request',status:'PASS',rejectedFor:'unexpected extra request',httpStatus:extra.status,receipt:requests.at(-1)});
    return {status:'PASS',recover,sessionId:completed.id,requests:ledger,...accounting,controls,
      committedBytes:prior?.bytes.length??null,priorSha256:prior?sha(prior.bytes):null,
      terminatedSha256:prior?sha(prior.terminatedBytes):null,
      restoredPrefixSha256:prior?sha(completed.bytes.subarray(0,prior.bytes.length)):null,
      finalSha256:sha(completed.bytes),elapsedMs:Math.round(performance.now()-start)};
  }finally{
    active?.kill('SIGKILL');server.closeAllConnections();
    await new Promise(r=>server.close(r));await rm(root,{recursive:true,force:true});
  }
}
const normal=await arm(false);
const recovered=await arm(true);
console.log(JSON.stringify({status:'PASS',scope:'native deterministic validation extension; scripted mock autonomy and explicit recovery',hostedInference:0,normal,recovered}));
