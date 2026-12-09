// Independent scoring interface: reads only final outputs, never model context.
import assert from "node:assert/strict";
import {readFileSync,existsSync} from "node:fs";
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
export function gradeRuns(root,cohort){
 const rows=cohort.order.map(([task,arm])=>{
  const path=join(root,task+"-"+arm,"result.json");
  if(!existsSync(path))return {task,arm,status:"not_run",correct:null,requests:null,toolCalls:null,inputTokens:null,outputTokens:null,elapsedMs:null};
  const r=JSON.parse(readFileSync(path,"utf8"));
  assert.equal(r.task,task);assert.equal(r.arm,arm);
  return {task,arm,status:r.status,correct:r.status==="complete"?grade(task,r.finalText):r.status==="budget_limited"?false:null,requests:r.requests,toolCalls:r.toolCalls,inputTokens:r.inputTokens,outputTokens:r.outputTokens,elapsedMs:r.elapsedMs};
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
if(process.argv[1]===fileURLToPath(import.meta.url)){
 const n=selfTest();if(process.argv[2]){const cohort=JSON.parse(readFileSync(new URL("./cohort.json",import.meta.url),"utf8"));console.log(JSON.stringify({graderControls:n,...gradeRuns(process.argv[2],cohort)}));}
 else console.log(JSON.stringify({graderControls:n}));
}
