// Only numeric fields, fixed order. Never emit generated text or response metadata.
import assert from "node:assert/strict";
import {readFileSync,existsSync} from "node:fs";
import {join} from "node:path";
import {gradeRuns} from "./grade.mjs";
import {BREAKERS} from "./breakers.mjs";
import {plan} from "./continuation.mjs";
plan();
const root=process.argv[2], read=p=>JSON.parse(readFileSync(p));
const cohort=read(new URL("cohort.json",import.meta.url));
const manifest=read(join(root,"manifest.json"));
assert.deepEqual(manifest.order,cohort.order);
assert.deepEqual(manifest.budget,BREAKERS);
assert.equal(manifest.mode,"live");
const {rows}=gradeRuns(root,cohort);
const states=["complete","budget_limited","unsettled","interrupted","not_run"];
const causes=[null,"length","request_ceiling","tools","repetition","session_timeout",
  "request_timeout","request_bytes","provider_http","elapsed_limit"];
const cells=rows.map((r,i)=>{
  const path=join(root,r.task+"-"+r.arm,"result.json");
  const raw=existsSync(path)?read(path):{};
  const attempts=raw.attempts??[];
  const peak=Math.max(0,...attempts.map(a=>a.usage?.output??0));
  const row=[i+1,states.indexOf(r.status),Number(r.correct===true),causes.indexOf(raw.breaker??null),
    r.requests,r.toolCalls,r.verificationCalls,r.rejectedCalls,Number(!!r.rejectedThenCorrect),
    r.inputTokens,r.outputTokens,peak,r.elapsedMs,raw.peakMs,raw.peakBytes,r.reserved,
    attempts[0]?.http??0,r.unsettled].map(n=>n??0);
  assert.ok(row.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=100000000));
  return row;
});
console.log(JSON.stringify(cells));
if(cells.some(r=>r[1]>1))process.exitCode=2;
