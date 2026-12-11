// Independent scoring interface: reads only final outputs, never model context.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync,existsSync,mkdtempSync,mkdirSync,writeFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
// Author-side deterministic reference vectors. Independent reviewer must derive and confirm before live use.
const KEY={"inventory-1":[40,33,38,19,43,19],"inventory-2":[20,39,37,22,38,24],"grouping-1":[26,24,50,43,36,50],"grouping-2":[19,49,59,41,29,66],"ordering-1":["B","E","C","A","D","G","F","H","I","J","K","L"],"ordering-2":["C","D","I","B","F","A","E","G","J","H","K","L"],"reconciliation-1":["CLOSED","CLOSED","READY","READY","READY","HELD"],"reconciliation-2":["HELD","READY","CLOSED","CLOSED","HELD","PENDING"]};
const DEV={"dev-inventory":[2,3,4,5,6,7],"dev-grouping":[-2,3,4,5,6,7],"dev-order":["B","A","C"],"dev-state":["READY","HELD","PENDING"]};
export function grade(task,text){
 const expected=KEY[task]??DEV[task];assert.ok(expected,"unknown task");
 if(typeof text!=="string"||text.length>4096)return false;
 try{
  // Strict single JSON object with exactly one values property; no duplicate keys.
  if(!/^\s*\{\s*"values"\s*:\s*\[[^\[\]{}]*\]\s*\}\s*$/.test(text))return false;
  const x=JSON.parse(text);
  return Object.keys(x).length===1&&Array.isArray(x.values)&&x.values.length===expected.length&&x.values.every((v,i)=>v===expected[i]);
 }catch{return false;}
}
// An admission is a conservative attempt count: a crash may occur before fetch.
function recoverInterrupted(dir,task,arm){
 const journal=join(dir,"journal.jsonl");
 const base={task,arm,status:existsSync(dir)?"interrupted":"not_run",correct:null,requests:null,toolCalls:null,inputTokens:null,outputTokens:null,elapsedMs:null,reserved:null,unsettled:null,verificationCalls:null,rejectedCalls:null,reportedInputTokens:null,reportedOutputTokens:null,attempts:[],journalTailIncomplete:false,journalError:null};
 if(!existsSync(journal))return base;
 const raw=readFileSync(journal,"utf8"),lines=raw.split("\n");
 // Only newline-terminated events are committed. Retain and flag a torn tail.
 const tail=lines.pop();base.journalTailIncomplete=tail.length>0;
 const attempts=new Map();let tools=0,seq=0,verificationCalls=0,rejectedCalls=0;
 const count=x=>Number.isSafeInteger(x)&&x>=0;
 for(const line of lines){
  try{
   const e=JSON.parse(line);
   assert.equal(e.seq,seq+1);
   if(e.event==="start"){assert.equal(e.task,task);assert.equal(e.arm,arm);}
   if(e.event==="admitted"){
    assert.equal(e.index,attempts.size+1);assert.ok(count(e.maxTokens)&&e.maxTokens>0);
    attempts.set(e.index,{index:e.index,reserved:e.maxTokens,http:null,usage:null,settled:false,stopReason:null});
   }else if(e.event==="tool")tools++;
   else if(e.event==="verification"){verificationCalls++;if(String(e.feedback).startsWith("REJECT"))rejectedCalls++;}
   else if(["http","usage","settled","unsettled","transport_error"].includes(e.event)){
    const a=attempts.get(e.index);assert.ok(a&&!a.settled);
    if(e.event==="http"){assert.ok(count(e.status));a.http=e.status;}
    else if(e.event==="usage"){
     const u=e.usage;assert.ok(u&&[u.input,u.output,u.total].every(count)&&u.total===u.input+u.output&&u.output<=a.reserved);
     if(a.usage)assert.deepEqual(a.usage,u);
     a.usage=u;
    }else if(e.event==="settled"){
     assert.ok(a.usage&&a.http===200);a.settled=true;a.stopReason=e.stopReason;
    }else if(e.event==="unsettled")a.stopReason=e.stopReason;
   }
   seq++;
  }catch{base.journalError="invalid committed event at line "+(seq+1);break;}
 }
 const rows=[...attempts.values()],settled=rows.filter(a=>a.settled),reported=rows.filter(a=>a.usage);
 const sum=(items,key)=>items.reduce((n,a)=>n+a.usage[key],0);
 return {...base,status:"interrupted",requests:rows.length,toolCalls:tools,verificationCalls,rejectedCalls,reserved:rows.reduce((n,a)=>n+a.reserved,0),unsettled:rows.length-settled.length,inputTokens:sum(settled,"input"),outputTokens:sum(settled,"output"),reportedInputTokens:sum(reported,"input"),reportedOutputTokens:sum(reported,"output"),attempts:rows};
}
export function gradeRuns(root,cohort){
 const rows=cohort.order.map(([task,arm])=>{
  const dir=join(root,task+"-"+arm),path=join(dir,"result.json");
  if(!existsSync(path))return recoverInterrupted(dir,task,arm);
  const r=JSON.parse(readFileSync(path,"utf8"));
  assert.equal(r.task,task);assert.equal(r.arm,arm);
  return {task,arm,status:r.status,correct:r.status==="complete"?grade(task,r.finalText):r.status==="budget_limited"?false:null,requests:r.requests,toolCalls:r.toolCalls,inputTokens:r.inputTokens,outputTokens:r.outputTokens,elapsedMs:r.elapsedMs,reserved:r.reserved??null,unsettled:r.unsettled??null,verificationCalls:r.verification?.length??null,rejectedCalls:r.verification?.filter(x=>x.feedback.startsWith("REJECT")).length??null,rejectedThenCorrect:r.status==="complete"&&grade(task,r.finalText)&&r.verification?.some(x=>x.feedback.startsWith("REJECT")&&!grade(task,x.candidate))||false};
 });
 const pairs=cohort.tasks.map(({id})=>({task:id,...Object.fromEntries(["A","B","C"].map(a=>[a,rows.find(r=>r.task===id&&r.arm===a)?.correct??null]))}));
 const contrasts=[["B","A"],["C","B"],["C","A"]].map(([x,y])=>{
  const ds=pairs.filter(p=>p[x]!==null&&p[y]!==null).map(p=>Number(p[x])-Number(p[y]));
  const win=ds.filter(d=>d===1).length,loss=ds.filter(d=>d===-1).length,n=win+loss;
  let binom=1,tail=0;for(let k=0;k<=Math.min(win,loss);k++){if(k)binom=binom*(n-k+1)/k;tail+=binom/2**n;}
  let state=6012026;const draws=[];if(ds.length)for(let i=0;i<10000;i++){let sum=0;for(let j=0;j<ds.length;j++){state=(Math.imul(state,1664525)+1013904223)>>>0;sum+=ds[Math.floor(state/4294967296*ds.length)];}draws.push(sum/ds.length);}draws.sort((a,b)=>a-b);
  return {contrast:x+"-"+y,matched:ds.length,wins:win,losses:loss,delta:ds.length?ds.reduce((a,b)=>a+b,0)/ds.length:null,exploratoryBootstrap95:draws.length?[draws[249],draws[9749]]:null,exactDiscordanceP:n?Math.min(1,2*tail):1};
 });
 const arms=["A","B","C"].map(arm=>{const rs=rows.filter(r=>r.arm===arm),observed=rs.filter(r=>r.verificationCalls!==null&&r.verificationCalls!==undefined);return {arm,planned:rs.length,complete:rs.filter(r=>r.status==="complete").length,correct:rs.filter(r=>r.correct===true).length,adoptionObserved:observed.length,adopted:observed.filter(r=>r.verificationCalls>0).length,rejectedThenCorrect:rs.filter(r=>r.rejectedThenCorrect).length};});
 return {rows,pairs,contrasts,arms};
}
export function selfTest(){
 for(const [task,values] of Object.entries({...KEY,...DEV})){
  const correct=JSON.stringify({values});
  assert.equal(grade(task,correct),true);
  assert.equal(grade(task,JSON.stringify({values:[null,...values.slice(1)]})),false);
  assert.equal(grade(task,JSON.stringify({values,extra:1})),false);
  assert.equal(grade(task,"prefix "+correct),false);
  assert.equal(grade(task,'{"values":[],"values":'+JSON.stringify(values)+'}'),false);
  assert.equal(grade(task,null),false);
 }
 assert.equal(grade("dev-inventory",'{"values":[3,2,4,5,6,7]}'),false);return 1+6*(Object.keys(KEY).length+Object.keys(DEV).length);
}
export function recoveryTest(){
 const root=mkdtempSync(join(tmpdir(),"pi-score-recovery-"));
 try{
  const cohort={order:[["inventory-1","A"],["inventory-1","B"]],tasks:[{id:"inventory-1"}]};
  const dir=join(root,"inventory-1-A");mkdirSync(dir);
  const j=join(dir,"journal.jsonl");
  const events=[
   {event:"start",task:"inventory-1",arm:"A"},
   {event:"admitted",index:1,maxTokens:512},
   {event:"http",index:1,status:200},
   {event:"usage",index:1,usage:{input:23,output:7,total:30}},
   {event:"settled",index:1,stopReason:"toolUse"},
   {event:"tool",name:"read",allowed:true},
   {event:"admitted",index:2,maxTokens:512},
   {event:"http",index:2,status:200},
   {event:"usage",index:2,usage:{input:31,output:9,total:40}},
   {event:"admitted",index:3,maxTokens:512}
  ];
  const data=events.map((e,i)=>JSON.stringify({seq:i+1,...e})).join("\n")+"\n";
  // No directory means not_run; a directory created before the journal means interrupted.
  let rows=gradeRuns(root,cohort).rows;assert.equal(rows[0].status,"interrupted");assert.equal(rows[0].requests,null);assert.equal(rows[1].status,"not_run");
  writeFileSync(j,data);
  let r=gradeRuns(root,cohort).rows[0];
  assert.equal(r.status,"interrupted");assert.equal(r.correct,null);assert.equal(r.requests,3);assert.equal(r.unsettled,2);assert.equal(r.reserved,1536);assert.equal(r.toolCalls,1);assert.equal(r.inputTokens,23);assert.equal(r.outputTokens,7);assert.equal(r.reportedInputTokens,54);assert.equal(r.reportedOutputTokens,16);assert.equal(r.attempts[2].usage,null);assert.equal(r.elapsedMs,null);
  writeFileSync(j,data+'{"seq":11,"event":');r=gradeRuns(root,cohort).rows[0];assert.equal(r.journalTailIncomplete,true);assert.equal(r.requests,3);assert.equal(r.journalError,null);
  writeFileSync(j,data+'invalid\n');r=gradeRuns(root,cohort).rows[0];assert.ok(r.journalError);assert.equal(r.requests,3);
  // Even a settled final answer without an atomic result remains interrupted.
  writeFileSync(j,data+JSON.stringify({seq:11,event:"end",status:"complete"})+"\n");assert.equal(gradeRuns(root,cohort).rows[0].correct,null);
  writeFileSync(join(dir,"result.json"),JSON.stringify({task:"inventory-1",arm:"A",status:"budget_limited",finalText:'{"values":[20,19,15,25]}',requests:1,unsettled:0}));r=gradeRuns(root,cohort).rows[0];assert.equal(r.status,"budget_limited");assert.equal(r.correct,false);assert.equal(r.unsettled,0);
  return 6;
 }finally{rmSync(root,{recursive:true,force:true});}
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
 const n=selfTest(),recoveryControls=recoveryTest();if(process.argv[2]){const manifest=JSON.parse(readFileSync(join(process.argv[2],"manifest.json"),"utf8"));assert.ok(["live","fixture"].includes(manifest.mode));const cohort=JSON.parse(readFileSync(new URL(manifest.mode==="live"?"./cohort.json":"./development.json",import.meta.url),"utf8"));assert.deepEqual(manifest.order,cohort.order);assert.equal(manifest.cohort,cohort.version);const sourceHashes=Object.fromEntries(["driver.mjs","cohort.json","grade.mjs","development.json"].map(n=>[n,createHash("sha256").update(readFileSync(new URL("./"+n,import.meta.url))).digest("hex")]));assert.deepEqual(manifest.sourceHashes,sourceHashes);for(const [task,arm] of cohort.order){const p=join(process.argv[2],task+"-"+arm,"result.json");if(existsSync(p))assert.equal(JSON.parse(readFileSync(p,"utf8")).mode,manifest.mode);}console.log(JSON.stringify({graderControls:n,recoveryControls,...gradeRuns(process.argv[2],cohort)}));}
 else console.log(JSON.stringify({graderControls:n,recoveryControls}));
}
