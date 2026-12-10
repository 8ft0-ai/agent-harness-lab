// Independent scoring interface: reads only final outputs, never model context.
import assert from "node:assert/strict";
import {readFileSync,existsSync,mkdtempSync,mkdirSync,writeFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
// Manually derived reference vectors. Independent reviewer must confirm before live use.
const KEY={inventory:[20,19,15,25],grouping:[21,14,19,13],ordering:["B","C","A","D","E","F"],reconciliation:["READY","CLOSED","PENDING","CLOSED"]};
export function grade(task,text){
 const expected=KEY[task];assert.ok(expected,"unknown task");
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
 const base={task,arm,status:existsSync(dir)?"interrupted":"not_run",correct:null,requests:null,toolCalls:null,inputTokens:null,outputTokens:null,elapsedMs:null,reserved:null,unsettled:null,reportedInputTokens:null,reportedOutputTokens:null,attempts:[],journalTailIncomplete:false,journalError:null};
 if(!existsSync(journal))return base;
 const raw=readFileSync(journal,"utf8"),lines=raw.split("\n");
 // Only newline-terminated events are committed. Retain and flag a torn tail.
 const tail=lines.pop();base.journalTailIncomplete=tail.length>0;
 const attempts=new Map();let tools=0,seq=0;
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
 return {...base,status:"interrupted",requests:rows.length,toolCalls:tools,reserved:rows.reduce((n,a)=>n+a.reserved,0),unsettled:rows.length-settled.length,inputTokens:sum(settled,"input"),outputTokens:sum(settled,"output"),reportedInputTokens:sum(reported,"input"),reportedOutputTokens:sum(reported,"output"),attempts:rows};
}
export function gradeRuns(root,cohort){
 const rows=cohort.order.map(([task,arm])=>{
  const dir=join(root,task+"-"+arm),path=join(dir,"result.json");
  if(!existsSync(path))return recoverInterrupted(dir,task,arm);
  const r=JSON.parse(readFileSync(path,"utf8"));
  assert.equal(r.task,task);assert.equal(r.arm,arm);
  return {task,arm,status:r.status,correct:r.status==="complete"?grade(task,r.finalText):r.status==="budget_limited"?false:null,requests:r.requests,toolCalls:r.toolCalls,inputTokens:r.inputTokens,outputTokens:r.outputTokens,elapsedMs:r.elapsedMs,reserved:r.reserved??null,unsettled:r.unsettled??null};
 });
 const pairs=cohort.tasks.map(({id})=>{const a=rows.find(r=>r.task===id&&r.arm==="A"),b=rows.find(r=>r.task===id&&r.arm==="B");return {task:id,A:a.correct,B:b.correct,delta:a.correct===null||b.correct===null?null:Number(b.correct)-Number(a.correct)};});
 return {rows,pairs,matchedComplete:pairs.filter(p=>p.delta!==null).length,Bonly:pairs.filter(p=>p.delta===1).length,Aonly:pairs.filter(p=>p.delta===-1).length};
}
export function selfTest(){
 for(const [task,values] of Object.entries(KEY)){
  const correct=JSON.stringify({values});
  assert.equal(grade(task,correct),true);
  assert.equal(grade(task,JSON.stringify({values:[...values].reverse()})),false);
  assert.equal(grade(task,JSON.stringify({values,extra:1})),false);
  assert.equal(grade(task,"prefix "+correct),false);
  assert.equal(grade(task,'{"values":[],"values":'+JSON.stringify(values)+'}'),false);
  assert.equal(grade(task,null),false);
 }
 return 24;
}
export function recoveryTest(){
 const root=mkdtempSync(join(tmpdir(),"pi-score-recovery-"));
 try{
  const cohort={order:[["inventory","A"],["inventory","B"]],tasks:[{id:"inventory"}]};
  const dir=join(root,"inventory-A");mkdirSync(dir);
  const j=join(dir,"journal.jsonl");
  const events=[
   {event:"start",task:"inventory",arm:"A"},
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
  writeFileSync(join(dir,"result.json"),JSON.stringify({task:"inventory",arm:"A",status:"budget_limited",finalText:'{"values":[20,19,15,25]}',requests:1,unsettled:0}));r=gradeRuns(root,cohort).rows[0];assert.equal(r.status,"budget_limited");assert.equal(r.correct,false);assert.equal(r.unsettled,0);
  return 6;
 }finally{rmSync(root,{recursive:true,force:true});}
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
 const n=selfTest(),recoveryControls=recoveryTest();if(process.argv[2]){const cohort=JSON.parse(readFileSync(new URL("./cohort.json",import.meta.url),"utf8"));console.log(JSON.stringify({graderControls:n,recoveryControls,...gradeRuns(process.argv[2],cohort)}));}
 else console.log(JSON.stringify({graderControls:n,recoveryControls}));
}
