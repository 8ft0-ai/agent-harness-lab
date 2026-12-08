import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {mkdtemp, mkdir, writeFile, readFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {createHash} from 'node:crypto';

const root = await mkdtemp(join(tmpdir(), 'pi-fixture-'));
const cli = '/opt/pi/node_modules/.bin/pi';
const cwd = join(root, 'workspace');
const session = join(root, 'sessions');
const token = 'synthetic-answer-7291';
const seed = 'Remember the synthetic fixture identifier.';
const recall = 'Repeat the earlier identifier.';
const requests = [];
const errors = [];
const digest = b => createHash('sha256').update(b).digest('hex');
let active;
await mkdir(cwd);
await mkdir(session);
const server = createServer(async (req,res) => {
  try {
    assert.equal(req.method,'POST');
    assert.equal(req.url,'/v1/chat/completions');
    let body = '';
    for await (const part of req) {
      body += part;
      assert.ok(body.length < 200000);
    }
    const data = JSON.parse(body);
    assert.equal(data.model,'fixture-model');
    assert.equal(data.stream,true);
    assert.ok(!data.tools || data.tools.length===0);
    const msgs = data.messages.filter(m=>m.role==='user'||m.role==='assistant');
    const index = requests.length;
    assert.ok(index<2,'unexpected extra request');
    assert.deepEqual(msgs.map(m=>m.role),index===0?['user']:['user','assistant','user']);
    const txt = m=> typeof m.content==='string'?m.content:JSON.stringify(m.content);
    assert.ok(txt(msgs[0]).includes(seed));
    if(index===1) {
      assert.ok(txt(msgs[1]).includes(token));
      assert.ok(txt(msgs[2]).includes(recall));
      assert.ok(!txt(msgs[2]).includes(token));
    }
    requests.push({roles:msgs.map(m=>m.role),model:data.model});
    res.writeHead(200,{'Content-Type':'text/event-stream'});
    const base={id:'fixture-'+index,object:'chat.completion.chunk',created:1,model:'fixture-model'};
    const send = x=>res.write('data: '+JSON.stringify({...base,...x})+'\n\n');
    send({choices:[{index:0,delta:{role:'assistant',content:token},finish_reason:null}]});
    send({choices:[{index:0,delta:{},finish_reason:'stop'}]});
    send({choices:[],usage:{prompt_tokens:23,completion_tokens:7,total_tokens:30}});
    res.end('data: [DONE]\n\n');
  } catch(e) {
    errors.push(String(e)); res.writeHead(400); res.end('fixture rejected request');
  }
});
await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok)});
const extension=join(root,'fixture.ts');
await writeFile(extension, 'import { writeFileSync } from "node:fs";\nexport default function(pi) { pi.on("session_start", (_event,ctx) => { writeFileSync(ctx.cwd + "/extension-marker", "loaded"); }); }\n');
async function run(label,prompt,existing) {
  const home=join(root,label);
  const agent=join(home,'agent');
  await mkdir(agent,{recursive:true});
  await rm(join(cwd,'extension-marker'),{force:true});
  await writeFile(join(agent,'models.json'),JSON.stringify({providers:{fixture:{baseUrl:'http://127.0.0.1:'+server.address().port+'/v1',api:'openai-completions',apiKey:'synthetic-only',models:[{id:'fixture-model',name:'Fixture',reasoning:false,input:['text'],contextWindow:8192,maxTokens:128,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}]}}}));
  const args=['--mode','rpc','--provider','fixture','--model','fixture-model','--thinking','off','--no-tools','--no-mcp','--no-extensions','--no-skills','--no-prompt-templates','--no-context-files','--no-approve','--extension',extension,'--session-dir',session];
  if(existing) args.push('--session',existing);
  const child=spawn(cli,args,{cwd,env:{PATH:'/usr/local/bin:/usr/bin:/bin',HOME:home,PI_CODING_AGENT_DIR:agent,PI_OFFLINE:'1',CI:'true'},stdio:['pipe','pipe','pipe']});
  active=child;
  let stderr='';
  child.stderr.on('data',d=>{stderr=(stderr+d).slice(-3000)});
  const events=[];
  const lines=createInterface({input:child.stdout});
  let fault;
  lines.on('line',line=>{try {events.push(JSON.parse(line))} catch(e){fault=new Error('non-JSON RPC output')}});
  const exit=new Promise((ok,fail)=>{child.once('error',fail);child.once('exit',(code,signal)=>ok({code,signal}))});
  async function wait(predicate) {
    const until=Date.now()+30000;
    while(Date.now()<until) {
      if(fault) throw fault;
      const found=events.find(predicate); if(found) return found;
      if(child.exitCode!==null||child.signalCode!==null) throw Error('Pi exited: '+stderr);
      await new Promise(r=>setTimeout(r,20));
    }
    throw Error('RPC timeout: '+stderr);
  }
  async function rpc(type,extra={}) {
    const id=label+'-'+type;
    child.stdin.write(JSON.stringify({id,type,...extra})+'\n');
    const r=await wait(e=>e.type==='response'&&e.id===id);
    assert.equal(r.success,true,JSON.stringify(r));
    return r.data;
  }
  try {
    const before=await rpc('get_state');
    await rpc('prompt',{message:prompt});
    await wait(e=>e.type==='agent_end');
    const state=await rpc('get_state');
    const history=await rpc('get_messages');
    assert.ok(history.messages.some(m=>m.role==='assistant'&&JSON.stringify(m.content).includes(token)));
    const last=history.messages.filter(m=>m.role==='assistant').at(-1);
    assert.equal(last.stopReason,'stop');
    assert.equal(last.usage.input,23);
    assert.equal(last.usage.output,7);
    assert.equal(await readFile(join(cwd,'extension-marker'),'utf8'),'loaded');
    assert.equal(state.sessionId,before.sessionId);
    assert.ok(state.sessionFile);
    child.stdin.end();
    const result=await Promise.race([exit,new Promise((_,fail)=>{const t=setTimeout(()=>fail(Error('exit timeout')),5000);t.unref()})]);
    assert.equal(result.code,0,stderr);
    return {id:state.sessionId,file:state.sessionFile,count:history.messages.length,usage:last.usage};
  } finally {
    if(child.exitCode===null&&child.signalCode===null) child.kill('SIGKILL');
    await exit; active=undefined; lines.close();
  }
}
try {
  const first=await run('seed',seed);
  const original=await readFile(first.file);
  const second=await run('resume',recall,first.file);
  const resumed=await readFile(second.file);
  assert.equal(first.id,second.id);
  assert.equal(resolve(first.file),resolve(second.file));
  assert.ok(resumed.length>original.length);
  assert.ok(resumed.subarray(0,original.length).equals(original));
  assert.equal(requests.length,2);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({status:'PASS',scope:'two processes; same container; mock only',seed: {count:first.count,usage:first.usage,sha256:digest(original)},resume:{count:second.count,usage:second.usage,sha256:digest(resumed)},requests,extension:'PASS'}));
} finally {
  active?.kill('SIGKILL');
  server.closeAllConnections();
  await new Promise(r=>server.close(r));
  await rm(root,{recursive:true,force:true});
}
