// #6 continuation bounds and usage reconciliation.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";

const sources = {
  "driver.mjs": "e5c2713fc2ffbc3adc5f4f758bdc51c77175d7989242c2886235abfa49b7ebfc",
  "cohort.json": "6ae7e2f1f231fee3bd8f331fd36eeb145c831d799c455c60de4f05abd87a1155",
  "development.json": "13727a94d1230718d343a31b8c501fe6d0c664cb1f1dbcc9fe80a99f935a4770",
  "grade.mjs": "e19627ab2f4d61fca7cef78bbd9efd0162c0013baa507b7f0ea87a88e78bb2c2",
  "../npm/package-lock.json": "086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f",
};
const prior = {
  revision: "294aa772402ed7f4f91b6ec9fab2d35884314201",
  score: "1411563ba328e12b15f3256daf054e82a1f4096d0a583c87534326438d942069",
  statuses: ["budget_limited", "budget_limited", "unsettled"],
  requests: 7, reserved: 28672, elapsedMs: 146510, bytes: 41647,
};

export function plan() {
  let order;
  for (const [name, digest] of Object.entries(sources)) {
    const bytes = readFileSync(new URL(name, import.meta.url));
    assert.equal(createHash("sha256").update(bytes).digest("hex"), digest, name);
    if (name === "cohort.json") order = JSON.parse(bytes).order;
  }
  assert.deepEqual(order.slice(0, 3), ["A","B","C"].map(arm => ["inventory-1",arm]));
  const cells = order.slice(prior.statuses.length);
  assert.equal(cells.length, 21);
  const requests = cells.length * 6;
  const limits = {requests, reserved: requests * 4096, bytes: requests * 32768,
    elapsedMs: cells.length * 300000, retries: 0, expenditureAUD: 0};
  const original = {requests: 144, reserved: 589824, bytes: 4718592, elapsedMs: 7200000};
  for (const k of Object.keys(original)) assert.ok(prior[k] + limits[k] <= original[k]);
  return {prior: structuredClone(prior), cells, limits};
}

// An interruption consumes the attempted cell. Never return another cell
// for this run after an unsettled or interrupted attempt.
export function nextCell(history) {
  const {cells} = plan();
  assert.ok(Array.isArray(history) && history.length <= cells.length);
  for (let i = 0; i < history.length; i++) {
    const {cell, status} = history[i];
    assert.deepEqual(cell, cells[i]);
    if (["interrupted","unsettled"].includes(status)) {
      assert.equal(i, history.length - 1);
      return null;
    }
    assert.ok(["complete","budget_limited"].includes(status));
  }
  return cells[history.length] ?? null;
}


// Cache subcounts must be attested by the wire, never inferred from a gap.
export function cachePartition(wire) {
  const count = n => Number.isSafeInteger(n) && n >= 0;
  if (!wire) return false;
  const details = wire.prompt_tokens_details;
  if (details !== undefined && (!details || typeof details !== "object" || Array.isArray(details))) return false;
  const reads = [details?.cached_tokens, wire.prompt_cache_hit_tokens, wire.cached_tokens]
    .filter(n => n !== undefined);
  const read = reads.length ? reads[0] : 0;
  const written = details?.cache_write_tokens === undefined ? 0 : details.cache_write_tokens;
  if (![read,written].every(count) || !reads.every(n => n === read) ||
      read + written > wire.prompt_tokens) return false;
  return {read,written};
}

export function usageMatches(wire, pi, maxOutput=4096) {
  const cache = cachePartition(wire);
  if (!cache || !pi) return false;
  const {read,written} = cache;
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const {prompt_tokens: input, completion_tokens: output, total_tokens: total} = wire;
  return [input,output,total,read,written].every(count) &&
    output <= maxOutput && input + output === total &&
    pi.cacheRead === read && pi.cacheWrite === written &&
    pi.input === input - read - written && pi.output === output && pi.totalTokens === total;
}
