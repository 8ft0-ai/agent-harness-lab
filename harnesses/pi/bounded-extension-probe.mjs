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
      receipt.usage={input:23,output:7};
      send({choices:[],usage:{prompt_tokens:23,completion_tokens:7,total_tokens:30}});
      res.end('data: [DONE]\n\n');
    }catch(e){
      errors.push(String(e));
      if(!res.headersSent)res.writeHead(400);
      res.end('fixture rejected request');
      active?.kill('SIGKILL');
    }
  });
  await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok)});
  async function run(label,message,existing,interrupt=false){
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
        held.destroy();
        return {id:before.sessionId,file:before.sessionFile,bytes:await readFile(before.sessionFile)};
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
      completed=await run('recovered',resumePrompt,prior.file);
      assert.equal(completed.id,prior.id);assert.equal(resolve(completed.file),resolve(prior.file));
      assert.ok(completed.bytes.length>prior.bytes.length);
      assert.ok(completed.bytes.subarray(0,prior.bytes.length).equals(prior.bytes));
    }else completed=await run('normal',prompt);
    assert.ok(hasResult(completed.bytes,wrongId,'rejected'));
    assert.ok(hasResult(completed.bytes,rightId,'accepted'));
    assert.equal(requests.length,limit);assert.deepEqual(errors,[]);
    const known=requests.filter(r=>r.usage);
    assert.equal(known.length,3);
    // Independently reconcile the settled synthetic usage against native records.
    const native=rows(completed.bytes).filter(r=>r.type==='message'&&r.message?.role==='assistant'&&r.message.usage?.input===23&&r.message.usage?.output===7);
    assert.equal(native.length,known.length);
    return {status:'PASS',recover,sessionId:completed.id,requests,knownSyntheticInput:69,knownSyntheticOutput:21,unsettledRequests:requests.filter(r=>!r.usage).length,priorSha256:prior?sha(prior.bytes):null,finalSha256:sha(completed.bytes),elapsedMs:Math.round(performance.now()-start)};
  }finally{
    active?.kill('SIGKILL');server.closeAllConnections();
    await new Promise(r=>server.close(r));await rm(root,{recursive:true,force:true});
  }
}
const normal=await arm(false);
const recovered=await arm(true);
console.log(JSON.stringify({status:'PASS',scope:'native deterministic validation extension; scripted mock autonomy and explicit recovery',hostedInference:0,normal,recovered}));
