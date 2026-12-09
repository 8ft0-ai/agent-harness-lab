import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {mkdtemp,mkdir,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';

const cli='/opt/pi/node_modules/.bin/pi';
const hash=b=>createHash('sha256').update(b).digest('hex');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const operation='fixture-001';
const firstCall='call_fixture_first';
const retryCall='call_fixture_retry';
const seed='Synthetic seed: establish session.';
const act='Apply the fixed synthetic effect.';
const retry='Explicit recovery: request the same synthetic operation again.';
const answer='synthetic-complete';
const extensionSource=(arm,hold)=>`
import { Type } from "typebox";
import { appendFileSync, writeFileSync, readFileSync } from "node:fs";
import { join } from "node:path";
export default function(pi) {
  pi.registerTool({
    name:"fixture_effect", label:"Fixture effect", description:"Apply a fixed synthetic local effect",
    parameters:Type.Object({operation:Type.Literal("fixture-001")}),
    async execute(id,params,signal,onUpdate,ctx) {
      if(params.operation!=="fixture-001") throw new Error("unexpected operation");
      const target=join(ctx.cwd,"effect.txt");
      appendFileSync(join(ctx.cwd,"attempts.txt"),id+"\\n");
      let duplicate=false;
      if(${JSON.stringify(arm)}==="raw") appendFileSync(target,params.operation+"\\n");
      else {
        try { writeFileSync(target,params.operation+"\\n",{flag:"wx"}); }
        catch(e) {
          if(e.code!=="EEXIST"||readFileSync(target,"utf8")!==params.operation+"\\n") throw e;
          duplicate=true;
        }
      }
      writeFileSync(join(ctx.cwd,"effect-observed"),id,{flag:"wx"});
      if(${hold}) await new Promise(r=>setTimeout(r,60000));
      return {content:[{type:"text",text:duplicate?"already applied":"applied"}],details:{duplicate}};
    }
  });
}
`;
function rows(bytes) {return bytes.toString('utf8').trimEnd().split('\n').map(JSON.parse);}
function hasResult(bytes,id) {return rows(bytes).some(r=>r.type==='message'&&r.message?.role==='toolResult'&&r.message.toolCallId===id);}
function hasCall(bytes,id) {return rows(bytes).some(r=>r.type==='message'&&r.message?.role==='assistant'&&r.message.content?.some?.(c=>c.type==='toolCall'&&c.id===id));}
async function arm(kind) {
  const root=await mkdtemp(join(tmpdir(),'pi-effect-'));
  const cwd=join(root,'workspace'), session=join(root,'sessions');
  await mkdir(cwd);await mkdir(session);
  const requests=[], errors=[];
  let active;
  const server=createServer(async(req,res)=>{
    try {
      assert.equal(req.method,'POST');assert.equal(req.url,'/v1/chat/completions');
      let body='';for await(const part of req){body+=part;assert.ok(body.length<200000);}
      const data=JSON.parse(body), n=requests.length;
      assert.ok(n<4,'unexpected provider request');
      assert.equal(data.model,'fixture-model');assert.equal(data.stream,true);
      assert.deepEqual(data.tools?.map(t=>t.function.name),['fixture_effect']);
      const msgs=data.messages.filter(m=>m.role!=='system');
      const users=msgs.filter(m=>m.role==='user').map(m=>JSON.stringify(m.content)).join('\n');
      assert.ok(users.includes(seed));
      if(n>=1) assert.ok(users.includes(act));
      if(n>=2) assert.ok(users.includes(retry));
      if(n===3) {
        const result=msgs.find(m=>m.role==='tool'&&m.tool_call_id===retryCall);
        assert.ok(result,'retry tool result absent');
        assert.ok(JSON.stringify(result.content).includes(kind==='raw'?'applied':'already applied'));
      }
      requests.push({roles:msgs.map(m=>m.role),kind:n===1||n===2?'tool':'text'});
      res.writeHead(200,{'Content-Type':'text/event-stream'});
      const base={id:'fixture-'+n,object:'chat.completion.chunk',created:1,model:'fixture-model'};
      const send=x=>res.write('data: '+JSON.stringify({...base,...x})+'\n\n');
      if(n===1||n===2) {
        send({choices:[{index:0,delta:{role:'assistant',tool_calls:[{index:0,id:n===1?firstCall:retryCall,type:'function',function:{name:'fixture_effect',arguments:JSON.stringify({operation})}}]},finish_reason:null}]});
        send({choices:[{index:0,delta:{},finish_reason:'tool_calls'}]});
      } else {
        send({choices:[{index:0,delta:{role:'assistant',content:answer},finish_reason:null}]});
        send({choices:[{index:0,delta:{},finish_reason:'stop'}]});
      }
      send({choices:[],usage:{prompt_tokens:23,completion_tokens:7,total_tokens:30}});
      res.end('data: [DONE]\n\n');
    } catch(e){errors.push(String(e));res.writeHead(400);res.end('fixture rejected request');}
  });
  await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok)});
  async function run(label,prompt,existing,hold=false){
    const home=join(root,label), agent=join(home,'agent'), extension=join(home,'fixture.ts');
    await mkdir(agent,{recursive:true});
    await rm(join(cwd,'effect-observed'),{force:true});
    await writeFile(extension,extensionSource(kind,hold));
    await writeFile(join(agent,'models.json'),JSON.stringify({providers:{fixture:{baseUrl:'http://127.0.0.1:'+server.address().port+'/v1',api:'openai-completions',apiKey:'synthetic-only',models:[{id:'fixture-model',name:'Fixture',reasoning:false,input:['text'],contextWindow:8192,maxTokens:128,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}]}}}));
    const args=['--mode','rpc','--provider','fixture','--model','fixture-model','--thinking','off','--no-builtin-tools','--no-mcp','--no-extensions','--no-skills','--no-prompt-templates','--no-context-files','--no-approve','--extension',extension,'--session-dir',session];
    if(existing) args.push('--session',existing);
    const child=spawn(cli,args,{cwd,env:{PATH:'/usr/local/bin:/usr/bin:/bin',HOME:home,PI_CODING_AGENT_DIR:agent,PI_OFFLINE:'1',CI:'true'},stdio:['pipe','pipe','pipe']});
    active=child;let stderr='',fault;const events=[];
    child.stderr.on('data',d=>{stderr=(stderr+d).slice(-3000)});
    const lines=createInterface({input:child.stdout});
    lines.on('line',line=>{try{events.push(JSON.parse(line))}catch(e){fault=e}});
    const exit=new Promise((ok,fail)=>{child.once('error',fail);child.once('exit',(code,signal)=>ok({code,signal}))});
    function alive(){if(fault)throw fault;if(child.exitCode!==null||child.signalCode!==null)throw Error('Pi exited: '+stderr);}
    async function wait(predicate){const until=Date.now()+30000;while(Date.now()<until){alive();const v=events.find(predicate);if(v)return v;await sleep(20);}throw Error('RPC timeout: '+stderr+'; fixture: '+errors.join('; '));}
    async function rpc(type,extra={},id=label+'-'+type){child.stdin.write(JSON.stringify({id,type,...extra})+'\n');const v=await wait(e=>e.type==='response'&&e.id===id);assert.equal(v.success,true,JSON.stringify(v));return v.data;}
    async function boundedExit(){let t;try{return await Promise.race([exit,new Promise((_,reject)=>{t=setTimeout(()=>reject(Error('exit timeout')),5000)})]);}finally{clearTimeout(t)}}
    try{
      const before=await rpc('get_state');
      const count=requests.length;
      await rpc('prompt',{message:prompt});
      if(hold){
        const until=Date.now()+15000;let marker;
        while(Date.now()<until){alive();try{marker=await readFile(join(cwd,'effect-observed'),'utf8');break;}catch(e){if(e.code!=='ENOENT')throw e;}await sleep(20);}
        assert.equal(marker,firstCall,'effect was not observed');
        assert.equal(await readFile(join(cwd,'effect.txt'),'utf8'),operation+'\n');
        assert.equal(requests.length,count+1);
        assert.ok(!events.some(e=>e.type==='agent_end'));
        const bytes=await readFile(existing);
        assert.ok(hasCall(bytes,firstCall),'native tool call not durable');
        assert.ok(!hasResult(bytes,firstCall),'tool result committed before kill');
        assert.ok(child.kill('SIGKILL'));assert.equal((await boundedExit()).signal,'SIGKILL');
        return {id:before.sessionId,file:before.sessionFile};
      }
      await wait(e=>e.type==='agent_end');
      const state=await rpc('get_state','',label+'-final-state');
      const history=await rpc('get_messages');
      const last=history.messages.filter(m=>m.role==='assistant').at(-1);
      assert.equal(last.stopReason,'stop');
      assert.ok(JSON.stringify(last.content).includes(answer));
      assert.equal(state.sessionId,before.sessionId);
      child.stdin.end();assert.equal((await boundedExit()).code,0,stderr);
      return {id:state.sessionId,file:state.sessionFile};
    }finally{if(child.exitCode===null&&child.signalCode===null)child.kill('SIGKILL');await exit;active=undefined;lines.close();}
  }
  try{
    const first=await run('seed',seed);
    const original=await readFile(first.file);
    const killed=await run('crash',act,first.file,true);
    assert.equal(killed.id,first.id);assert.equal(resolve(killed.file),resolve(first.file));
    const partial=await readFile(first.file);
    assert.ok(partial.subarray(0,original.length).equals(original));
    assert.ok(hasCall(partial,firstCall));assert.ok(!hasResult(partial,firstCall));
    const recovered=await run('recovery',retry,first.file);
    const final=await readFile(recovered.file);
    assert.equal(recovered.id,first.id);assert.equal(resolve(recovered.file),resolve(first.file));
    assert.ok(final.subarray(0,partial.length).equals(partial));
    assert.ok(hasCall(final,retryCall));assert.ok(hasResult(final,retryCall));
    assert.equal(await readFile(join(cwd,'attempts.txt'),'utf8'),firstCall+'\n'+retryCall+'\n');
    const effects=(await readFile(join(cwd,'effect.txt'),'utf8')).trimEnd().split('\n');
    assert.deepEqual(effects,kind==='raw'?[operation,operation]:[operation]);
    assert.equal(requests.length,4);assert.deepEqual(errors,[]);
    return {arm:kind,status:'PASS',sessionId:first.id,attempts:2,effects:effects.length,firstResultAbsentAtCrash:true,retryResultCommitted:true,seedSha256:hash(original),crashSha256:hash(partial),finalSha256:hash(final),requests};
  }finally{active?.kill('SIGKILL');server.closeAllConnections();await new Promise(r=>server.close(r));await rm(root,{recursive:true,force:true});}
}
const raw=await arm('raw');
const guarded=await arm('idempotent');
console.log(JSON.stringify({status:'PASS',scope:'synthetic fixed extension effect; explicit retry; local idempotency',raw,guarded,nativeExactlyOnce:false}));
