import test from "node:test";
import assert from "node:assert/strict";
import {plan, nextCell, usageMatches} from "./continuation.mjs";

const {prior,cells,limits} = plan();
test("only cells 4–24, retaining the first three outcomes and charges", () => {
  assert.deepEqual(prior.statuses, ["budget_limited","budget_limited","unsettled"]);
  assert.equal(new Set(cells.map(cell => JSON.stringify(cell))).size, 21);
  assert.ok(cells.every(([id]) => id !== "inventory-1"));
  for (const a of "ABC") assert.equal(cells.filter(([,arm]) => arm === a).length, 7);
  assert.deepEqual(limits, {requests:126, reserved:516096, bytes:4128768,
    elapsedMs:6300000, retries:0, expenditureAUD:0});
  assert.deepEqual(["requests","reserved","elapsedMs","bytes"].map(k => prior[k]+limits[k]),
    [133,544768,6446510,4170415]);
});
test("synthetic history walks the frozen suffix exactly once", () => {
  const history = [];
  for (const cell of cells) {
    assert.deepEqual(nextCell(history), cell);
    history.push({cell, status:history.length%2 ? "complete" : "budget_limited"});
  }
  assert.equal(nextCell(history), null);
});
test("reject prefix replay, duplicates, gaps, reorder and unknown states", () => {
  const row = cell => ({cell,status:"complete"});
  for (const h of [[row(["inventory-1","C"])],[row(cells[1])],[row(cells[0]),row(cells[0])],
                   [row(cells[0]),row(cells[2])],[{cell:cells[0],status:"pending"}]]) {
    assert.throws(() => nextCell(h));
  }
});
test("every operational interruption stops the suffix", () => {
  for (const status of ["interrupted","unsettled"]) {
    const h = [{cell:cells[0],status}];
    assert.equal(nextCell(h), null);
    assert.throws(() => nextCell([...h,{cell:cells[1],status:"complete"}]));
  }
});
const wire = {prompt_tokens:128,completion_tokens:20,total_tokens:148};
const pi = {input:64,cacheRead:64,cacheWrite:0,output:20,totalTokens:148};
test("exact reported cache partitions reconcile, including zero cache", () => {
  assert.ok(usageMatches(wire,{...pi,input:128,cacheRead:0}));
  for (const fields of [{cached_tokens:64},{prompt_cache_hit_tokens:64},
                        {prompt_tokens_details:{cached_tokens:64}}]) {
    assert.ok(usageMatches({...wire,...fields},pi));
  }
  assert.ok(usageMatches({...wire,prompt_tokens_details:{cached_tokens:64,cache_write_tokens:8}},
    {...pi,input:56,cacheWrite:8}));
});
test("never explain away an unreported or inconsistent difference", () => {
  for (const fields of [{},{cached_tokens:63},{cached_tokens:null},{cached_tokens:-1},
      {cached_tokens:64,prompt_cache_hit_tokens:65},{cached_tokens:64,total_tokens:149},
      {cached_tokens:129},{cached_tokens:64,completion_tokens:4097,total_tokens:4225}]) {
    assert.equal(usageMatches({...wire,...fields},pi),false);
  }
  for (const field of Object.keys(pi)) assert.equal(usageMatches({...wire,cached_tokens:64},
    {...pi,[field]:pi[field]+1}),false);
});
