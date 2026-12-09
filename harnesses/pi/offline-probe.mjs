import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {mkdtemp, mkdir, writeFile, readFile, rm, readdir, lstat, realpath} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve, basename, dirname} from 'node:path';
import {createHash} from 'node:crypto';

const [mode='both', revision, runId, witness, currentRun=runId] = process.argv.slice(2);
assert.ok(['both','seed','resume','interrupt'].includes(mode));
const cross = mode === 'seed' || mode === 'resume';
const transfer = '/transfer';
if (cross) {
  assert.match(revision,/^[a-f0-9]{40}$/);
  assert.match(runId,/^[0-9]+$/);
  assert.match(currentRun,/^[0-9]+$/);
  assert.match(witness,/^[a-f0-9]{64}$/);
}
const root = cross ? '/tmp/pi-cross-runner' : await mkdtemp(join(tmpdir(), 'pi-fixture-'));
if (cross) await mkdir(root);
const cli = '/opt/pi/node_modules/.bin/pi';
const cwd = join(root, 'workspace');
const session = join(root, 'sessions');
const token = 'synthetic-answer-7291';
const seed = 'Remember the synthetic fixture identifier.';
const recall = 'Repeat the earlier identifier.';
const interrupted = 'Synthetic interrupted turn; do not complete.';
let interruptedUserDurable = false;
let heldResponse;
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
    const index = requests.length + (mode === 'resume' ? 1 : 0);
    assert.ok(requests.length < (cross ? 1 : mode === 'interrupt' ? 3 : 2),'unexpected extra request');
    const roles = msgs.map(m=>m.role);
    if (mode === 'interrupt' && index === 2) {
      assert.equal(roles[0],'user'); assert.equal(roles[1],'assistant');
      assert.ok(roles.slice(2).every(r=>r==='user'));
      assert.ok(roles.length===3 || roles.length===4);
    } else assert.deepEqual(roles,index===0?['user']:['user','assistant','user']);
    const txt = m=> typeof m.content==='string'?m.content:JSON.stringify(m.content);
    assert.ok(txt(msgs[0]).includes(seed));
    if(index>0) {
      assert.ok(txt(msgs[1]).includes(token));
      const tail=msgs.slice(2).map(txt).join('\n');
      assert.ok(!tail.includes(token));
      if(mode==='interrupt' && index===1) assert.ok(tail.includes(interrupted));
      else {
        assert.ok(tail.includes(recall));
        if(mode==='interrupt') assert.equal(tail.includes(interrupted),interruptedUserDurable);
      }
    }
    requests.push({roles:msgs.map(m=>m.role),model:data.model});
    if (mode==='interrupt' && index===1) { heldResponse=res; return; }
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
async function run(label,prompt,existing,killDuringRequest=false) {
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
    if (killDuringRequest) {
      const until=Date.now()+10000;
      while (!heldResponse && Date.now()<until) {
        if (fault) throw fault;
        if(child.exitCode!==null||child.signalCode!==null) throw Error('Pi exited before interruption');
        await new Promise(r=>setTimeout(r,20));
      }
      assert.ok(heldResponse,'provider request never reached held state');
      assert.ok(!events.some(e=>e.type==='agent_end'),'turn unexpectedly completed');
      assert.equal(requests.length,2);
      assert.ok(child.kill('SIGKILL'));
      const result=await Promise.race([exit,new Promise((_,fail)=>{const t=setTimeout(()=>fail(Error('kill exit timeout')),5000);t.unref()})]);
      assert.equal(result.signal,'SIGKILL');
      heldResponse.destroy();
      return {id:before.sessionId,file:before.sessionFile};
    }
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
const lockSha = '086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f';
async function regularBytes(path, max) {
  const st = await lstat(path);
  assert.ok(st.isFile() && !st.isSymbolicLink() && st.size > 0 && st.size <= max);
  return readFile(path);
}
function nativeHeader(bytes,id) {
  const header = JSON.parse(bytes.toString('utf8').split('\n')[0]);
  assert.equal(header.type,'session');
  assert.equal(header.id,id);
  assert.equal(header.cwd,cwd);
  assert.ok(Number.isInteger(header.version) && header.version > 0);
  return header.version;
}
function validateManifest(m, bytes) {
  assert.deepEqual(Object.keys(m).sort(), ['schema','harness','version','lockSha','revision','runId','witness','id','name','nativeVersion','cwd','size','sha256'].sort());
  assert.equal(m.schema,1); assert.equal(m.harness,'pi'); assert.equal(m.version,'1.8.0');
  assert.equal(m.lockSha,lockSha); assert.equal(m.revision,revision); assert.equal(m.runId,runId);
  assert.match(m.witness,/^[a-f0-9]{64}$/); assert.notEqual(m.witness,witness);
  assert.match(m.id,/^[a-zA-Z0-9_-]{1,128}$/);
  assert.match(m.name,/^[a-zA-Z0-9_.-]{1,200}\.jsonl$/);
  assert.equal(basename(m.name),m.name); assert.equal(m.cwd,cwd);
  assert.equal(m.size,bytes.length); assert.equal(m.sha256,digest(bytes));
  assert.equal(m.nativeVersion,nativeHeader(bytes,m.id));
}
try {
  if (mode === 'seed') {
    assert.deepEqual(await readdir(transfer),[]);
    const first=await run('seed',seed);
    assert.equal(dirname(await realpath(first.file)),session);
    const name=basename(first.file);
    assert.match(name,/^[a-zA-Z0-9_.-]{1,200}\.jsonl$/);
    const bytes=await regularBytes(first.file,1024*1024);
    const m={schema:1,harness:'pi',version:'1.8.0',lockSha,revision,runId,witness,id:first.id,name,nativeVersion:nativeHeader(bytes,first.id),cwd,size:bytes.length,sha256:digest(bytes)};
    assert.equal(requests.length,1); assert.deepEqual(errors,[]);
    await writeFile(join(transfer,'session.jsonl'),bytes,{flag:'wx'});
    await writeFile(join(transfer,'manifest.json'),JSON.stringify(m)+'\n',{flag:'wx'});
    console.log(JSON.stringify({status:'PASS',scope:'seed',manifest:m,usage:first.usage,requests,extension:'PASS'}));
  } else if (mode === 'resume') {
    assert.deepEqual((await readdir(transfer)).sort(),['manifest.json','session.jsonl']);
    const m=JSON.parse(await regularBytes(join(transfer,'manifest.json'),8192));
    const original=await regularBytes(join(transfer,'session.jsonl'),1024*1024);
    validateManifest(m,original);
    // Negative controls run before spawning Pi or writing its session.
    assert.throws(()=>validateManifest({...m,revision:'0'.repeat(40)},original));
    assert.throws(()=>validateManifest({...m,witness},original));
    assert.throws(()=>validateManifest({...m,name:'../escape.jsonl'},original));
    assert.throws(()=>validateManifest(m,Buffer.concat([original,Buffer.from('x')])));
    assert.throws(()=>validateManifest({...m,id:'incorrect'},original));
    assert.equal(requests.length,0);
    const path=join(session,m.name);
    await writeFile(path,original,{flag:'wx'});
    const second=await run('resume',recall,path);
    const resumed=await regularBytes(second.file,1024*1024);
    assert.equal(second.id,m.id); assert.equal(resolve(second.file),resolve(path));
    assert.ok(resumed.length>original.length);
    assert.ok(resumed.subarray(0,original.length).equals(original));
    assert.equal(requests.length,1); assert.deepEqual(errors,[]);
    console.log(JSON.stringify({status:'PASS',scope:currentRun===runId?'distinct-runner same-workflow restore':'distinct-runner cross-workflow-run restore',revision,runId,currentRun,sourceWitness:m.witness,witness,id:second.id,seedSha256:m.sha256,resumeSha256:digest(resumed),seedBytes:original.length,resumeBytes:resumed.length,usage:second.usage,requests,extension:'PASS',negativeControls:5}));
  } else if (mode === 'interrupt') {
    const first=await run('seed',seed);
    const original=await regularBytes(first.file,1024*1024);
    const stopped=await run('interrupted',interrupted,first.file,true);
    assert.equal(stopped.id,first.id);
    assert.equal(resolve(stopped.file),resolve(first.file));
    const after=await regularBytes(first.file,1024*1024);
    assert.ok(after.subarray(0,original.length).equals(original));
    const rows=after.toString('utf8').trimEnd().split('\n').map(JSON.parse);
    interruptedUserDurable=rows.some(row=>row.type==='message'&&row.message?.role==='user'&&JSON.stringify(row.message.content).includes(interrupted));
    const addedRows=after.subarray(original.length).toString('utf8').trim().split('\n').filter(Boolean).map(JSON.parse);
    assert.ok(!addedRows.some(row=>row.type==='message'&&row.message?.role==='assistant'&&row.message.stopReason==='stop'),'unexpected completed assistant turn');
    const recovered=await run('recovery',recall,first.file);
    const resumed=await regularBytes(recovered.file,1024*1024);
    assert.equal(recovered.id,first.id);
    assert.equal(resolve(recovered.file),resolve(first.file));
    assert.ok(resumed.length>after.length);
    assert.ok(resumed.subarray(0,after.length).equals(after));
    assert.equal(requests.length,3); assert.deepEqual(errors,[]);
    console.log(JSON.stringify({status:'PASS',scope:'native SIGKILL during held mock request; explicit recovery',id:first.id,seedBytes:original.length,interruptedBytes:after.length,resumedBytes:resumed.length,seedSha256:digest(original),interruptedSha256:digest(after),resumedSha256:digest(resumed),interruptedUserDurable,completedInterruptedTurn:false,requests,usage:recovered.usage,extension:'PASS'}));
  } else {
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
  }
} finally {
  active?.kill('SIGKILL');
  server.closeAllConnections();
  await new Promise(r=>server.close(r));
  await rm(root,{recursive:true,force:true});
}
