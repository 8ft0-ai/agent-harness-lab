// Only aggregates leave the disposable runner. Never print a journal or response.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {gradeRuns} from "./grade.mjs";
import {plan} from "./continuation.mjs";

const root = process.argv[2];
const {cells,prior,limits} = plan();
const manifest = JSON.parse(readFileSync(join(root,"manifest.json")));
assert.equal(manifest.mode,"live");
assert.deepEqual(manifest.order,cells);
assert.deepEqual(manifest.prior,prior);
assert.deepEqual(manifest.limits,limits);
const cohort = JSON.parse(readFileSync(new URL("cohort.json",import.meta.url)));
const {rows,arms,contrasts} = gradeRuns(root,{
  order:cells, tasks:cohort.tasks.filter(t => cells.some(([id]) => id === t.id))
});
const count = status => rows.filter(r => r.status === status).length;
const sum = k => rows.reduce((n,r) => n + (r[k] ?? 0),0);
const complete = count("complete"), limited = count("budget_limited");
const requests = sum("requests"), reserved = sum("reserved"), elapsedMs = sum("elapsedMs");
assert.ok(requests <= limits.requests && reserved <= limits.reserved);
console.log(JSON.stringify({segment:"4-24",complete,limited,unsettled:count("unsettled"),
  interrupted:count("interrupted"),unrun:count("not_run"),requests,reserved,elapsedMs,arms,contrasts}));
if (complete + limited !== cells.length || elapsedMs > limits.elapsedMs) process.exitCode=2;
