// #32: offline native delivery qualification, not a live runner.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import {
  mkdtempSync, mkdirSync, readFileSync, writeFileSync, rmSync,
} from "node:fs";
import { dirname, join } from "node:path";
import {
  createAgentSession, DefaultResourceLoader, ModelRuntime, SessionManager, SettingsManager,
} from "@earendil-works/pi-coding-agent";

assert.deepEqual(process.argv.slice(2), ["--offline"], "offline mode only");
assert.deepEqual(Object.keys(process.env).filter(k => /(?:KEY|TOKEN|SECRET|PROXY)/i.test(k)), []);
const source = n => readFileSync(new URL(n, import.meta.url), "utf8");
const digest = str => createHash("sha256").update(str).digest("hex");
const skill = source("SKILL.md");
const [separator, frontmatter, body] = skill.match(/^---\n([\s\S]+?)\n---\n([\s\S]+)$/)?.slice(0, 3) ?? [];
assert.equal(separator, skill);
assert.deepEqual(frontmatter.split("\n").map(line => line.split(": ")[0]), ["name", "description"]);
const name = frontmatter.match(/^name: ([a-z-]+)\n/)?.[1];
assert.equal(name, "evidence-check");
const prompt = source("prompt.txt");
const developmentTask = JSON.stringify({ sample: "stockroom-2", records: ["d01", "d04"] }) + "\n";
const modelId = "nvidia/nemotron-3.5-lightning-30b-a3b";
const signature = "make a private checklist";
const mockFinal = '{"decision":"hold","evidence":{"sample":"d01"}}';
const fixtureKey = "synthetic-only";
const file = (p, s) => writeFileSync(p, s, { flag: "wx", mode: 0o600 });
const encode = (id, path) => ({
  role: "assistant", tool_calls: [{
    index: 0, id, type: "function", function: { name: "read", arguments: JSON.stringify({ path }) },
  }],
});

async function qualify(arm, scenario) {
  const dir = mkdtempSync("/tmp/pi32-");
  const cwd = join(dir, "workspace"), agentDir = join(dir, "profile");
  mkdirSync(cwd); mkdirSync(agentDir);
  const inputPath = join(cwd, "task.json");
  const skillPath = join(agentDir, "skills", name, "SKILL.md");
  const mockPrompt = arm === "B" ? prompt + "\n" + body : prompt;
  file(inputPath, developmentTask);
  if (arm === "C") {
    mkdirSync(dirname(skillPath), { recursive: true });
    file(skillPath, skill);
  }
  let discovered = false, delivered = false, loadCalls = 0, inputCalls = 0, denied = 0;
  let session, requests = 0, wire = 0, settled = 0, failures = [], terminal;
  const streamEvidence = new Map();
  const server = createServer(async (req, res) => {
    const n = ++wire;
    try {
      assert.equal(req.url, "/v1/chat/completions");
      assert.equal(req.method, "POST");
      assert.equal(req.headers.authorization, "Bearer " + fixtureKey);
      const cs = [];
      for await (const chunk of req) cs.push(chunk);
      const p = JSON.parse(Buffer.concat(cs));
      assert.equal(p.model, modelId);
      assert.equal(p.max_tokens, 512);
      assert.equal(p.stream, true);
      assert.equal(p.stream_options.include_usage, true);
      assert.deepEqual(p.tools.map(t => t.function.name), ["read"]);
      const system = p.messages.filter(m => m.role === "system").map(m => m.content).join("\n");
      const user = p.messages.find(m => m.role === "user")?.content?.map(c => c.text).join("");
      assert.equal(user, mockPrompt, "exact user prompt bytes");
      assert.equal(system.includes("<available_skills>"), arm === "C");
      assert.equal(system.includes(skillPath), arm === "C");
      assert.equal(system.includes(signature), false, "body must never be in the system prompt");
      assert.equal(user.includes(signature), arm === "B");
      if (n === 1) {
        discovered = system.includes(skillPath);
        assert.equal(p.messages.some(m => m.role === "tool"), false);
      }
      if (scenario !== "read" || n <= 2) {
        assert.equal(p.messages.some(m => m.role === "tool" && JSON.stringify(m.content).includes(signature)), false);
      }
      const toolResult = id => p.messages.find(m => m.role === "tool" && m.tool_call_id === id)?.content;
      let delta, finish = "tool_calls";
      if (n === 1 && scenario === "denied") {
        delta = encode("read_denied", "../profile/models.json");
      } else if (n === 1) {
        delta = encode("read_task", "task.json");
      } else {
        assert.equal(toolResult("read_task"), developmentTask, "native task read must reach provider");
        if (n === 2 && scenario === "read") {
          delta = encode("read_skill", skillPath);
        } else {
          if (scenario === "read") {
            assert.equal(toolResult("read_skill"), skill, "exact bytes delivered by native read");
            delivered = true;
          }
          delta = { role: "assistant", content: mockFinal };
          finish = "stop";
        }
      }
      res.writeHead(200, { "Content-Type": "text/event-stream" });
      const send = chunk => res.write("data: " + JSON.stringify({
        id: "synthetic-" + n, object: "chat.completion.chunk", created: 1, model: modelId, ...chunk,
      }) + "\n\n");
      send({ choices: [{ index: 0, delta, finish_reason: null }] });
      send({ choices: [{ index: 0, delta: {}, finish_reason: finish }] });
      send({ choices: [], usage: { prompt_tokens: 23, completion_tokens: 7, total_tokens: 30 } });
      res.end("data: [DONE]\n\n");
    } catch (e) {
      failures.push(String(e));
      if (!res.headersSent) res.writeHead(400);
      res.end("synthetic assertion failed");
    }
  });
  const abort = AbortSignal.timeout(20_000);
  try {
    await new Promise((resolve, reject) => {
      server.once("error", reject);
      server.listen(0, "127.0.0.1", resolve);
    });
    const baseUrl = "http://127.0.0.1:" + server.address().port + "/v1";
    const modelsPath = join(agentDir, "models.json");
    file(modelsPath, JSON.stringify({ providers: { nvidia: {
      baseUrl, api: "openai-completions", apiKey: fixtureKey,
      models: [{ id: modelId, name: "Synthetic", reasoning: false, input: ["text"],
        contextWindow: 32768, maxTokens: 512, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
      }],
    } } }));
    const modelRuntime = await ModelRuntime.create({
      modelsPath, authPath: join(agentDir, "auth.json"),
      allowModelNetwork: false, refreshOnCreate: false,
    });
    const model = modelRuntime.getModel("nvidia", modelId);
    assert.equal(model?.baseUrl, baseUrl);
    const settingsManager = SettingsManager.inMemory({
      retry: { enabled: false, maxRetries: 0, provider: { maxRetries: 0, timeoutMs: 5000 } },
      compaction: { enabled: false },
    });
    const resourceLoader = new DefaultResourceLoader({
      cwd, agentDir, settingsManager, noSkills: false, noContextFiles: true, noPromptTemplates: true,
      disabledBuiltinExtensions: ["mcp", "codemode", "tool_search"],
    });
    await resourceLoader.reload();
    const loaded = resourceLoader.getSkills().skills;
    assert.deepEqual(loaded.map(s => s.filePath), arm === "C" ? [skillPath] : []);
    ({ session } = await createAgentSession({
      cwd, agentDir, modelRuntime, model, thinkingLevel: "off", resourceLoader, settingsManager,
      scopedModels: [{ model }], tools: ["read"], sessionManager: SessionManager.inMemory(cwd),
    }));
    assert.deepEqual(session.getActiveToolNames(), ["read"]);
    const nativeTool = session.agent.beforeToolCall;
    session.agent.beforeToolCall = async (ctx, signal) => {
      const p = ctx.args?.path;
      if (ctx.toolCall.name === "read" && (p === inputPath || p === "task.json")) {
        inputCalls++;
        return nativeTool?.(ctx, signal);
      }
      if (ctx.toolCall.name === "read" && p === skillPath && loaded.some(s => s.filePath === p)) {
        loadCalls++;
        return nativeTool?.(ctx, signal);
      }
      denied++;
      return { block: true, terminate: true, reason: "read outside fixture boundary" };
    };
    const stockStream = session.agent.streamFunction;
    session.agent.streamFunction = (m, ctx, options) => stockStream(m, ctx, {
      ...options, apiKey: fixtureKey, maxTokens: 512, temperature: 1, maxRetries: 0, timeoutMs: 5000,
      onProviderStreamEvent(event) {
        assert.equal(event.model, modelId);
        if (event.usage) {
          assert.deepEqual(
            [event.usage.prompt_tokens, event.usage.completion_tokens, event.usage.total_tokens],
            [23, 7, 30],
          );
          assert.ok(!streamEvidence.has(requests));
          streamEvidence.set(requests, event.id);
        }
      },
      async fetch(input, options) {
        assert.equal(denied, 0, "stop after invalid read");
        assert.equal(requests, settled, "previous physical request did not settle");
        assert.equal(String(input), baseUrl + "/chat/completions");
        assert.equal(options.method, "POST");
        assert.ok(Buffer.byteLength(options.body) <= 32768);
        assert.ok(++requests <= 4);
        const signals = [abort, AbortSignal.timeout(5000)];
        if (options.signal) signals.push(options.signal);
        return fetch(input, { ...options, redirect: "error", signal: AbortSignal.any(signals) });
      },
    });
    session.subscribe(e => {
      if (e.type === "message_end" && e.message.role === "assistant") {
        terminal = e.message;
        if (streamEvidence.has(requests) && terminal.usage?.totalTokens === 30) settled++;
      }
    });
    // C's prompt is exactly A's. Only the mock credentials/provider below
    // know the scripted read; the stock resource loader constructs the catalogue.
    await session.prompt(mockPrompt);
    assert.deepEqual(failures, []);
    assert.equal(discovered, arm === "C");
    assert.equal(loadCalls, scenario === "read" ? 1 : 0);
    assert.equal(delivered, scenario === "read");
    assert.equal(inputCalls, scenario === "denied" ? 0 : 1);
    assert.equal(denied, scenario === "denied" ? 1 : 0);
    const expected = scenario === "read" ? 3 : scenario === "denied" ? 1 : 2;
    assert.equal(wire, expected);
    assert.equal(requests, expected);
    assert.equal(settled, expected);
    if (scenario !== "denied") {
      assert.equal(terminal?.stopReason, "stop");
      assert.equal(terminal?.content.filter(c => c.type === "text").map(c => c.text).join(""), mockFinal);
    }
    return { arm, scenario, discovered, loadCalls, delivered, inputCalls, denied, requests, settled };
  } finally {
    await session?.dispose();
    server.closeAllConnections();
    if (server.listening) await new Promise(resolve => server.close(resolve));
    rmSync(dir, { recursive: true, force: true });
  }
}
const results = [];
for (const [arm, scenario] of [
  ["A", "normal"], ["B", "normal"], ["C", "normal"], ["C", "read"], ["A", "denied"],
]) results.push(await qualify(arm, scenario));
console.log(JSON.stringify({ status: "PASS", native: "Pi 1.8.0", node: process.version, bodySha256: digest(body), results }, null, 2));
