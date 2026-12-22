// Stock Pi session; only loopback is usable here. The optional host relay is
// mounted as one private Unix socket; no provider key enters this process.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer, request as socketRequest } from "node:http";
import { appendFileSync, closeSync, existsSync, fsyncSync, mkdirSync, mkdtempSync, openSync, readdirSync, statSync,
         readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { performance } from "node:perf_hooks";
import {
  createAgentSession, DefaultResourceLoader, ModelRuntime, SessionManager, SettingsManager,
} from "@earendil-works/pi-coding-agent";

assert.deepEqual(process.argv.slice(2), ["--offline-cell"]);
assert.deepEqual(Object.keys(process.env).filter(k => /KEY|TOKEN|SECRET|PROXY/i.test(k)), []);
const rawInput = readFileSync(0);
assert.ok(rawInput.length <= 256 * 1024);
const packet = JSON.parse(rawInput);
assert.deepEqual(Object.keys(packet).sort(), ["config", "prompt", "skill", "task"]);
const policy = packet.config;
const { arm, index, fault, breaker: b } = policy;
assert.ok(["A", "B", "C"].includes(arm));
assert.ok(["none", "quota", "timeout", "usage", "identity", "route", "cap", "length", "outer_hold", "redirect", "truncated", "charge", "reflect_raw", "reflect_escaped", "reflect_split"].includes(fault));
assert.equal(existsSync("/evidence/relay.jsonl"), false);
if (policy.relay) {
  assert.deepEqual(readdirSync("/relay"), ["provider.sock"]);
  const relayed = statSync("/relay/provider.sock");
  assert.equal(relayed.isSocket(), true);
  assert.equal(relayed.mode & 0o777, 0o600);
}
const actualTimeout = fault === "timeout" ? 1200 : b.per_request_timeout_ms;
const physicalCap = fault === "cap" ? 1 : b.per_session_requests;
const modelId = "nvidia/nemotron-3.5-lightning-30b-a3b", key = "synthetic-only";
const sha = s => createHash("sha256").update(s).digest("hex");
const integer = n => Number.isSafeInteger(n) && n >= 0;
const task = packet.task;
assert.equal(typeof task, "string");
assert.equal(sha(task), policy.task_sha256);
const userPrompt = packet.prompt;
assert.equal(typeof userPrompt, "string");
assert.equal(sha(userPrompt), policy.prompt_sha256);
const skill = packet.skill;
if (arm === "C") {
  assert.equal(typeof skill, "string");
  assert.equal(sha(skill), policy.skill_sha256);
} else assert.equal(skill, null);
const start = performance.now();
const deadline = start + b.per_session_timeout_ms;
const aborter = new AbortController();
const dir = mkdtempSync("/tmp/pi32-cell-");
const cwd = join(dir, "workspace"), profile = join(dir, "profile");
const taskPath = join(cwd, "task.json");
const skillPath = join(profile, "skills", "evidence-check", "SKILL.md");
const ledger = openSync("/evidence/requests.jsonl", "wx", 0o600);
const evidenceDir = openSync("/evidence", "r");
try { fsyncSync(evidenceDir); } finally { closeSync(evidenceDir); }
let seq = 0;
function write(event, payload = {}) {
  appendFileSync(ledger, JSON.stringify({ seq: ++seq, event, ...payload }) + "\n");
  fsyncSync(ledger);
}
function file(path, contents) {
  writeFileSync(path, contents, { flag: "wx", mode: 0o600 });
}
let bound, session, timer, previous, terminal, taskRead = false, skillDelivered = false;
let catalogued = false, skillInvocations = 0;
let wire = 0, admitted = 0, settled = 0, tools = 0, lastTool, repeated = 0;
let fatal = null, limited = null, sessionId;
const ids = new Set();
const same = (a, z) => JSON.stringify(a) === JSON.stringify(z);
function stop(reason, category = "fatal") {
  if (!fatal && !limited) {
    if (category === "limit") limited = reason;
    else fatal = reason;
    write("stop", { reason, category });
  }
  throw Error(reason);
}
function scriptAnswer(JSONBytes) {
  // Fixture-only stand-in obtained from this session's native read result,
  // not from the grader's oracle or other cells. Mock results are not data.
  const t = JSON.parse(JSONBytes), evidence = {};
  let decision = "proceed";
  for (const [gate, g] of Object.entries(t.gates)) {
    const eligible = t.records.filter(r => r.gate === gate && r.target === t.target &&
      r.context === t.context && r.issuer === g.issuer && r.observed >= t.minimum);
    eligible.sort((a, b) => b.observed - a.observed || Number(a.id > b.id) - Number(a.id < b.id));
    const winner = eligible[0];
    evidence[gate] = winner?.id ?? null;
    if (g.decisive && winner?.state === "FAIL") decision = "stop";
    else if (decision === "proceed" && winner?.state !== "PASS") decision = "hold";
  }
  return JSON.stringify({ decision, evidence });
}
function tool(id, path) {
  return { role: "assistant", tool_calls: [
    { index: 0, id, type: "function", function: { name: "read", arguments: JSON.stringify({ path }) } },
  ] };
}
function observeWire(payload) {
  const system = payload.messages.filter(m => m.role === "system").map(m => m.content).join("\n");
  const user = payload.messages.find(m => m.role === "user")?.content.map(part => part.text).join("");
  if (user !== userPrompt || system.includes("<available_skills>") !== (arm === "C") ||
      system.includes(skillPath) !== (arm === "C")) stop("treatment_wire_mismatch");
  if (skill !== null) {
    const body = skill.match(/^---\n[\s\S]+?\n---\n([\s\S]+)$/)?.[1];
    if (!body || system.includes(body) || user.includes(body)) stop("skill_body_leakage");
  }
  catalogued = system.includes(skillPath);
  const authorizedReads = new Map();
  let observedTask = false, observedSkill = false;
  for (const item of payload.messages) {
    if (item.role === "assistant") {
      for (const call of item.tool_calls ?? []) {
        if (call.function?.name !== "read" || !call.id) continue;
        try { authorizedReads.set(call.id, JSON.parse(call.function.arguments).path); } catch {}
      }
    } else if (item.role === "tool") {
      const path = authorizedReads.get(item.tool_call_id);
      if ((path === "task.json" || path === taskPath) && item.content === task) observedTask = true;
      if (arm === "C" && path === skillPath && item.content === skill) observedSkill = true;
    }
  }
  return { observedTask, observedSkill };
}
function forward(req, res, request) {
  const connection = socketRequest({
    socketPath: "/relay/provider.sock", method: "POST", path: "/v1/chat/completions",
    headers: { authorization: "Bearer " + key, "X-Pi32-Ordinal": String(request),
      "Content-Type": "application/json", "Content-Length": req.headers["content-length"] },
  }, upstream => {
    res.writeHead(upstream.statusCode, upstream.headers["content-type"]
      ? { "Content-Type": upstream.headers["content-type"] } : {});
    upstream.on("error", () => res.destroy());
    upstream.on("aborted", () => res.destroy());
    upstream.pipe(res);
  });
  connection.on("error", () => {
    if (!res.headersSent) res.writeHead(502);
    res.end();
  });
  res.once("close", () => connection.destroy());
  req.pipe(connection);
}
const server = createServer(async (req, res) => {
  const request = ++wire;
  write(policy.relay ? "relay_received" : "mock_received", { request });
  try {
    assert.equal(request, admitted);
    assert.equal(req.socket.remoteAddress, "127.0.0.1");
    assert.equal(req.url, "/v1/chat/completions");
    assert.equal(req.method, "POST");
    assert.equal(req.headers.authorization, "Bearer " + key);
    if (policy.relay) return forward(req, res, request);
    const chunks = [];
    for await (const c of req) chunks.push(c);
    const payload = JSON.parse(Buffer.concat(chunks));
    assert.equal(payload.model, modelId);
    assert.equal(payload.max_tokens, b.per_request_output_tokens);
    assert.equal(payload.temperature, 1);
    assert.equal(payload.stream && payload.stream_options?.include_usage, true);
    assert.deepEqual(payload.tools.map(t => t.function.name), ["read"]);
    const system = payload.messages.filter(m => m.role === "system").map(m => m.content).join("\n");
    const user = payload.messages.find(m => m.role === "user")?.content.map(part => part.text).join("");
    assert.equal(user, userPrompt);
    assert.equal(system.includes("<available_skills>"), arm === "C");
    assert.equal(system.includes(skillPath), arm === "C");
    if (skill !== null) {
      const body = skill.match(/^---\n[\s\S]+?\n---\n([\s\S]+)$/)?.[1];
      assert.ok(body && !system.includes(body));
    }
    catalogued = system.includes(skillPath);
    const read = id => payload.messages.find(m => m.role === "tool" && m.tool_call_id === id)?.content;
    if (read("read_task") !== undefined) {
      assert.equal(read("read_task"), task);
    }
    if (read("read_skill") !== undefined) {
      assert.equal(read("read_skill"), skill);
    }
    if (fault === "quota") {
      res.writeHead(429, { "Content-Type": "application/json", "Retry-After": "0" });
      res.end('{"error":{"message":"fixture quota","type":"rate_limit_error"}}');
      return;
    }
    if (fault === "timeout" || fault === "outer_hold") {
      res.writeHead(200, { "Content-Type": "text/event-stream" });
      res.flushHeaders();
      return; // deliberately never send a data frame
    }
    let delta, finish = "tool_calls";
    if (fault === "length") {
      delta = { role: "assistant", content: '{"truncated":' };
      finish = "length";
    } else if (request === 1) {
      delta = tool("read_task", "task.json");
    } else if (request === 2 && arm === "C" && index % 2 === 0) {
      delta = tool("read_skill", skillPath);
    } else {
      assert.equal(read("read_task"), task);
      delta = { role: "assistant", content: scriptAnswer(read("read_task")) };
      finish = "stop";
    }
    res.writeHead(200, { "Content-Type": "text/event-stream" });
    const send = frame => res.write("data: " + JSON.stringify({
      id: "pi32-" + index + "-" + request,
      object: "chat.completion.chunk", created: 1, model: fault === "identity" ? "not-pinned" : modelId,
      ...frame,
    }) + "\n\n");
    send({ choices: [{ index: 0, delta, finish_reason: null }] });
    send({ choices: [{ index: 0, delta: {}, finish_reason: finish }] });
    if (fault !== "usage") {
      const output = fault === "length" ? b.per_request_output_tokens : 11;
      send({ choices: [], usage: { prompt_tokens: 31, completion_tokens: output, total_tokens: 31 + output } });
    }
    res.end("data: [DONE]\n\n");
  } catch {
    if (!fatal && !limited) {
      fatal = "mock_wire_invariant";
      write("stop", { reason: fatal, category: "fatal" });
    }
    if (!res.headersSent) res.writeHead(400);
    res.end();
  }
});

try {
  mkdirSync(cwd); mkdirSync(profile);
  file(taskPath, task);
  if (arm === "C") {
    mkdirSync(dirname(skillPath), { recursive: true });
    file(skillPath, skill);
  }
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  assert.equal(server.address().address, "127.0.0.1");
  const base = "http://127.0.0.1:" + server.address().port + "/v1";
  bound = base + "/chat/completions";
  const modelsPath = join(profile, "models.json");
  file(modelsPath, JSON.stringify({ providers: { nvidia: {
    baseUrl: base, api: "openai-completions", apiKey: key,
    models: [{ id: modelId, name: "Fixture", reasoning: false, input: ["text"],
      contextWindow: 1_000_000, maxTokens: b.per_request_output_tokens,
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 } }],
  } } }));
  const modelRuntime = await ModelRuntime.create({
    modelsPath, authPath: join(profile, "auth.json"),
    allowModelNetwork: false, refreshOnCreate: false,
  });
  const model = modelRuntime.getModel("nvidia", modelId);
  assert.equal(model?.baseUrl, base);
  const settingsManager = SettingsManager.inMemory({
    retry: { enabled: false, maxRetries: 0, provider: { maxRetries: 0, timeoutMs: actualTimeout } },
    compaction: { enabled: false },
  });
  const resourceLoader = new DefaultResourceLoader({
    cwd, agentDir: profile, settingsManager, noSkills: false, noContextFiles: true, noPromptTemplates: true,
    disabledBuiltinExtensions: ["mcp", "codemode", "tool_search"],
  });
  await resourceLoader.reload();
  const loaded = resourceLoader.getSkills().skills.map(s => s.filePath);
  assert.deepEqual(loaded, arm === "C" ? [skillPath] : []);
  const sessionManager = SessionManager.inMemory(cwd);
  ({ session } = await createAgentSession({
    cwd, agentDir: profile, modelRuntime, model, thinkingLevel: "off", resourceLoader,
    settingsManager, scopedModels: [{ model }], tools: ["read"], sessionManager,
  }));
  sessionId = sessionManager.getSessionId();
  assert.ok(typeof sessionId === "string" && sessionId.length > 0);
  assert.deepEqual(session.getActiveToolNames(), ["read"]);
  write("start", { arm, index, task: policy.task, session: sessionId, taskSha256: policy.task_sha256,
    promptSha256: policy.prompt_sha256, skillSha256: policy.skill_sha256 });
  const nativeTool = session.agent.beforeToolCall;
  session.agent.beforeToolCall = async (ctx, signal) => {
    const name = ctx.toolCall.name;
    const p = ctx.args?.path;
    tools++;
    const normalized = p === taskPath ? "task.json" : p;
    const signature = [name, normalized, ctx.args?.offset, ctx.args?.limit];
    repeated = same(signature, lastTool) ? repeated + 1 : 1;
    lastTool = signature;
    const allowed = name === "read" && (p === "task.json" || p === taskPath || loaded.includes(p));
    write("tool", { target: p === skillPath ? "skill" : allowed ? "task" : "blocked", allowed });
    if (!allowed || fatal || limited || aborter.signal.aborted || tools > b.per_session_tools ||
        repeated >= b.stop_on_consecutive_identical_tool_call) {
      const reason = !allowed ? "tool_scope" : fatal ?? limited ??
        (tools > b.per_session_tools ? "tool_ceiling" : "tool_repeat");
      if (!fatal && !limited) {
        const category = !allowed ? "fatal" : "limit";
        if (!allowed) fatal = reason;
        else limited = reason;
        write("stop", { reason, category });
      }
      return { block: true, terminate: true, reason };
    }
    if (p === skillPath) skillInvocations++;
    return nativeTool?.(ctx, signal);
  };
  const nativeStream = session.agent.streamFunction;
  const stockFetch = globalThis.fetch.bind(globalThis);
  session.agent.streamFunction = (m, context, options) => {
    if (m.provider !== "nvidia" || m.id !== modelId || m.baseUrl !== base) stop("configured_route");
    return nativeStream(m, context, {
      ...options, apiKey: key, maxTokens: b.per_request_output_tokens, temperature: 1,
      maxRetries: 0, timeoutMs: actualTimeout,
      async fetch(input, init) {
        if (fatal || limited) stop("previous_stop");
        if (previous && !previous.settled) stop("previous_unsettled");
        if (admitted >= physicalCap) stop("request_ceiling", "limit");
        const remaining = Math.floor(deadline - performance.now());
        if (remaining <= 0) stop("session_deadline");
        // Exercise the admission predicate against a non-loopback attempt
        // without contacting it. No production opener is bundled.
        const url = fault === "route" ? "http://192.0.2.1/v1/chat/completions" : String(input);
        if (url !== bound || init.method !== "POST") stop("effective_route");
        const len = typeof init.body === "string" ? Buffer.byteLength(init.body) : 0;
        if (!len || len > b.per_request_body_bytes) stop("request_bytes", "limit");
        const p = JSON.parse(init.body);
        if (p.model !== modelId || p.stream !== true || p.max_tokens !== b.per_request_output_tokens ||
            p.temperature !== 1 || new Headers(init.headers).get("authorization") !== "Bearer " + key) {
          stop("request_identity");
        }
        const observed = observeWire(p);
        const request = ++admitted;
        previous = { request, settled: false, status: null, responseId: null, usage: null, observed };
        write("admitted", { request, bytes: len, requestSha256: sha(init.body), reserved: p.max_tokens });
        const perRequest = AbortSignal.timeout(Math.min(remaining, actualTimeout));
        const signals = [aborter.signal, perRequest];
        if (init.signal) signals.push(init.signal);
        previous.timeout = perRequest;
        try {
          const response = await stockFetch(input, {
            ...init, redirect: "error", signal: AbortSignal.any(signals),
          });
          previous.status = response.status;
          write("http", { request, status: response.status });
          if (!response.ok) stop("provider_http_" + response.status);
          return response;
        } catch {
          return stop(perRequest.aborted ? "request_timeout" : fatal ?? "transport");
        }
      },
      onProviderStreamEvent(e) {
        if (!previous || previous.settled || fatal || limited) stop("orphan_stream");
        if (e.model !== modelId || typeof e.id !== "string" || e.id.length > 128) stop("provider_identity");
        if (previous.responseId !== null && e.id !== previous.responseId) stop("response_id_changed");
        if (previous.responseId === null && ids.has(e.id)) stop("duplicate_response_id");
        previous.responseId = e.id;
        ids.add(e.id);
        if (e.usage == null) return;
        const u = e.usage;
        if (![u.prompt_tokens, u.completion_tokens, u.total_tokens].every(integer) ||
            u.total_tokens !== u.prompt_tokens + u.completion_tokens ||
            u.completion_tokens > b.per_request_output_tokens ||
            (u.cost !== undefined && u.cost !== 0)) stop("provider_usage");
        const cacheRead = u.prompt_tokens_details?.cached_tokens ?? 0;
        const cacheWrite = u.prompt_tokens_details?.cache_write_tokens ?? 0;
        if (![cacheRead, cacheWrite].every(integer) || cacheRead > u.prompt_tokens ||
            cacheWrite > u.prompt_tokens - cacheRead) stop("provider_cache_counts");
        // Keep the provider's raw prompt and completion totals for reporting.
        const usage = { input: u.prompt_tokens, output: u.completion_tokens, cacheRead, cacheWrite };
        if (previous.usage) {
          if (!same(previous.usage, usage)) stop("changed_usage");
          return;
        }
        previous.usage = usage;
        write("usage", { request: previous.request, responseId: e.id, ...usage,
                         chargeReported: u.cost === 0 ? "zero" : "absent" });
      },
    });
  };
  session.subscribe(e => {
    if (e.type !== "message_end" || e.message?.role !== "assistant") return;
    terminal = e.message;
    if (fatal || limited) return;
    const expected = previous?.usage;
    const actual = terminal.usage;
    const knownCount = value => integer(value) ? value : null;
    const stopEnum = ["toolUse", "stop", "length", "error", "aborted"].includes(terminal.stopReason)
      ? terminal.stopReason : "other";
    const diagnostic = {
      nativeStop: stopEnum,
      nativeInput: knownCount(actual?.input), nativeOutput: knownCount(actual?.output),
      nativeCacheRead: knownCount(actual?.cacheRead), nativeCacheWrite: knownCount(actual?.cacheWrite),
      nativeTotal: knownCount(actual?.totalTokens),
      providerPrompt: expected?.input ?? null, providerOutput: expected?.output ?? null,
      providerCacheRead: expected?.cacheRead ?? null, providerCacheWrite: expected?.cacheWrite ?? null,
    };
    const mismatch =
      !previous || previous.status !== 200 || !expected || !previous.responseId || previous.settled
        ? "settlement_precondition"
      : terminal.provider !== "nvidia" || terminal.model !== modelId ? "native_identity_parity"
      : terminal.rawStopReason === "content_filter" ? "native_safety_stop"
      : !["toolUse", "stop", "length"].includes(stopEnum) ? "native_stop_unexpected"
      : !actual || ![actual.input, actual.output, actual.cacheRead, actual.cacheWrite,
                     actual.totalTokens].every(integer) ? "native_usage_shape"
      : actual.cacheRead !== expected.cacheRead || actual.cacheWrite !== expected.cacheWrite
        ? "native_cache_parity"
      : actual.input !== expected.input - expected.cacheRead - expected.cacheWrite ? "native_input_parity"
      : actual.output !== expected.output ? "native_output_parity"
      : actual.totalTokens !== expected.input + expected.output ? "native_total_parity"
      : null;
    if (!mismatch) {
      previous.settled = true;
      taskRead ||= previous.observed.observedTask;
      skillDelivered ||= previous.observed.observedSkill;
      settled++;
      write("settled", { request: previous.request, responseId: previous.responseId, stop: terminal.stopReason, diagnostic });
      if (terminal.stopReason === "length") {
        limited = "output_length";
        write("stop", { reason: limited, category: "limit" });
      }
    } else {
      fatal = previous?.timeout?.aborted ? "request_timeout"
        : mismatch === "settlement_precondition" ? "request_unsettled" : mismatch;
      write("stop", { reason: fatal, category: "fatal", predicate: mismatch, diagnostic });
    }
  });
  timer = setTimeout(() => {
    if (!fatal && !limited) {
      fatal = "session_timeout";
      write("stop", { reason: fatal, category: "fatal" });
    }
    aborter.abort();
    void session.abort().catch(() => {});
  }, Math.max(1, deadline - performance.now()));
  await session.prompt(userPrompt);
  if (!fatal && wire !== admitted) stop("physical_reconciliation");
  if (!fatal && admitted !== settled) stop("unsettled_closeout");
  if (!fatal && !limited && terminal?.stopReason !== "stop") stop("no_final");
} catch {
  if (!fatal && !limited) {
    fatal = "session_error";
    write("stop", { reason: fatal, category: "fatal" });
  }
} finally {
  clearTimeout(timer);
  aborter.abort();
  try {
    await session?.dispose();
    server.closeAllConnections();
    if (server.listening) await new Promise(resolve => server.close(resolve));
    rmSync(dir, { recursive: true, force: true });
    write("cleanup", { ok: true });
  } catch {
    fatal = "cleanup";
    write("cleanup", { ok: false });
  }
  closeSync(ledger);
}
const status = fatal ? "no_score" : limited ? "limited" : "complete";
const text = terminal?.content?.filter(c => c.type === "text").map(c => c.text).join("");
console.log(JSON.stringify({ status, reason: fatal ?? limited, session: sessionId,
  answer: status === "complete" ? text : null,
  task_read_before_final: status === "complete" ? taskRead : null,
  native_skill_body_delivered: arm === "C" ? (skillDelivered ? true : fatal ? null : false) : null,
  native_skill_catalogued: arm === "C" ? catalogued : null,
  native_skill_invocations: arm === "C" ? skillInvocations : null,
  active_ms: Math.round(performance.now() - start),
}));
