// Execute the shipped adapter, with controlled HTTP/DOM boundaries, not a browser.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

class Element {
  constructor() {
    this.value = ""; this.textContent = ""; this.hidden = true;
    this.disabled = false; this.children = []; this.dataset = {}; this.events = {};
  }
  addEventListener(name, callback) { this.events[name] = callback; }
  append(node) { this.children.push(node); }
  replaceChildren() { this.children = []; }
  close() { this.hidden = true; }
  showModal() { this.hidden = false; }
  focus() {}
  async fire(name) { await this.events[name]({preventDefault() {}}); }
}
const elements = new Map();
const $ = (id) => {
  if (!elements.has(id)) elements.set(id, new Element());
  return elements.get(id);
};
const buttons = ["audio-1", "audio-2", "output-root", "audio-list"].map((id) => {
  const button = new Element(); button.dataset.browse = id; return button;
});
let state = {busy: false, jobs: [], error: ""};
let pollFailure = false;
let rejectStart = false;
let suggestionNumber = 0;
const scenario = process.argv[3];
const requests = [];
const timers = [];
const browsePath = "/local/ parent with spaces ";
const pickedAudio = browsePath + "/ leading audio.wav";
const context = {
  document: {getElementById: $, createElement: () => new Element(), querySelectorAll: () => buttons},
  window: {location: {hash: "#test-token"}, setTimeout: (callback) => timers.push(callback)},
  fetch: async (path, options) => {
    requests.push({path, options});
    if (path === "/api/state" && pollFailure) throw new Error("controlled connection loss");
    let data = state;
    let ok = true;
    if (path === "/api/presets") data = {presets: ["iuris-ribbon-refined", "iuris-moving-mouth"]};
    if (path.startsWith("/api/output-suggestion")) data = scenario === "installed-output" ? {
      output_parent: "/Dane Łódź/output",
      output_root: `/Dane Łódź/output/readable pair -- ${++suggestionNumber}`
    } : {output_parent: "", output_root: ""};
    if (path.startsWith("/api/browse")) data = {
      path: browsePath, parent: "/local", entries: [{name: " leading audio.wav", path: pickedAudio, directory: false}]
    };
    if (path === "/api/start" && rejectStart) { data = {error: "output already exists"}; ok = false; }
    return {ok, status: ok ? 200 : 409, json: async () => data};
  }
};
const flush = () => new Promise((resolve) => setImmediate(resolve));
async function tick() {
  assert.equal(timers.length, 1, "exactly one pending state poll");
  await timers.shift()();
}
function allText(node) { return node.textContent + node.children.map(allText).join("\n"); }

async function main() {
  vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), context);
  await flush();
  assert.equal($("settings").disabled, false);
  if (scenario === "reconnect-idle" || scenario === "reconnect-running") {
    const running = scenario === "reconnect-running";
    state = {
      busy: running,
      error: "one job failed; inspect logs",
      jobs: [{audio: "/local/bad.wav", preset: "iuris-moving-mouth", state: "FAILED", error: "Check the audio. Log: /local/failure.log"}]
    };
    await tick();
    pollFailure = true;
    await tick();
    assert.equal($("settings").disabled, true);
    assert.equal($("connection-error").hidden, false);
    assert.match($("connection-error").textContent, /controlled connection loss/);
    assert.match($("error").textContent, /one job failed/);
    assert.match(allText($("jobs")), /Check the audio/);
    pollFailure = false;
    await tick(); // first good response must clear only the connection alert
    assert.equal($("connection-error").hidden, true);
    assert.equal($("connection-error").textContent, "");
    assert.equal($("settings").disabled, running);
    assert.match($("error").textContent, /one job failed/);
    assert.match(allText($("jobs")), /failure.log/);
    state = {busy: false, error: "", jobs: []};
    await tick();
    assert.equal($("settings").disabled, false);
  } else if (scenario === "reconnect-validation") {
    $("audio-1").value = "/local/a.wav"; $("audio-2").value = "/local/b.wav";
    $("output-root").value = "/local/out";
    rejectStart = true;
    await $("render-form").fire("submit");
    assert.match($("error").textContent, /output already exists/);
    pollFailure = true; await tick();
    pollFailure = false; await tick();
    assert.equal($("connection-error").hidden, true);
    assert.match($("error").textContent, /output already exists/);
  } else if (scenario === "paths") {
    const paths = [" /absolute/leading.wav", "/local/ leading audio.wav ", "/local/ fresh output \t"];
    ["audio-1", "audio-2", "output-root"].forEach((id, i) => { $(id).value = paths[i]; });
    await $("render-form").fire("submit");
    const sent = JSON.parse(requests.find((r) => r.path === "/api/start").options.body);
    assert.deepEqual(sent.jobs.map((j) => j.audio), paths.slice(0, 2));
    assert.equal(sent.output_root, paths[2]);
    // Leading whitespace before an absolute root is not silently repaired; host validation decides.
    for (const id of ["audio-1", "audio-2", "output-root"]) {
      const previous = $(id).value; $(id).value = " \t ";
      const before = requests.length;
      await $("render-form").fire("submit");
      assert.equal(requests.length, before, "blank path must not be submitted");
      assert.match($("error").textContent, /Enter both audio paths/);
      $(id).value = previous;
    }
    await buttons[0].fire("click"); await flush();
    await $("entries").children[0].fire("click");
    assert.equal($("audio-1").value, pickedAudio);
    await buttons[2].fire("click"); await flush();
    $("folder-name").value = " new output \t";
    await $("choose-output").fire("click");
    assert.equal($("output-root").value, browsePath + "/ new output \t");
    const previous = $("output-root").value;
    $("folder-name").value = " \t ";
    await $("choose-output").fire("click");
    assert.equal($("output-root").value, previous);
    assert.equal($("browse-error").hidden, false);
  } else if (scenario === "same-style") {
    $("queue-mode").value = "same-style";
    await $("queue-mode").fire("change"); await flush();
    assert.equal($("mixed-style").disabled, true);
    assert.equal($("same-style").hidden, false);
    assert.ok(requests.some((r) => r.path === "/api/output-suggestion?mode=same-style"));
    const paths = ["/local/z.wav", "/local/ żółć.wav ", pickedAudio];
    $("audio-list").value = paths.slice(0, 2).join("\r\n") + "\n  \n";
    await buttons[3].fire("click"); await flush();
    await $("entries").children[0].fire("click");
    assert.ok($("audio-list").value.endsWith(pickedAudio));
    $("output-root").value = "/local/new output";
    await $("render-form").fire("submit");
    const sent = JSON.parse(requests.find((r) => r.path === "/api/start").options.body);
    assert.deepEqual(sent, {audio: paths, output_root: "/local/new output"});
    $("queue-mode").value = "mixed";
    await $("queue-mode").fire("change"); await flush();
    assert.equal($("mixed-style").disabled, false);
    assert.equal($("same-style").disabled, true);
    assert.equal($("output-root").value, "/local/new output");
  } else if (scenario === "installed-output") {
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 1");
    assert.equal($("suggest-output").hidden, false);
    assert.match($("output-default").textContent, /Default parent: \/Dane Łódź\/output/);
    await $("preset-1").fire("change"); await flush();
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 2");
    const custom = "/Własny żółć/ dokładny wynik ";
    $("output-root").value = custom;
    await $("preset-2").fire("change"); await flush();
    assert.equal($("output-root").value, custom, "preset changes preserve custom path");
    $("audio-1").value = "/Dane Łódź/a.wav"; $("audio-2").value = "/Dane Łódź/b.wav";
    await $("render-form").fire("submit");
    assert.equal(JSON.parse(requests.find((r) => r.path === "/api/start").options.body).output_root, custom);
    await $("suggest-output").fire("click"); await flush();
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 3");
    state = {busy: true, jobs: [], error: ""}; await tick();
    state = {busy: false, jobs: [], error: ""}; await tick(); await flush();
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 4", "new child after queue");
  } else { throw new Error("unknown scenario: " + scenario); }
  console.log("PASSED " + scenario);
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
