// Execute the shipped adapter, with controlled HTTP/DOM boundaries, not a browser.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

class Element {
  constructor(tag = "") {
    this.tag = tag;
    this.value = ""; this.textContent = ""; this.hidden = false;
    this.disabled = false; this.children = []; this.dataset = {}; this.events = {};
  }
  addEventListener(name, callback) { this.events[name] = callback; }
  append(node) { this.children.push(node); }
  replaceChildren() { this.children = []; }
  close() { this.hidden = true; }
  showModal() { this.hidden = false; }
  focus() {}
  select() {}
  reportValidity() { return true; }
  contains() { return true; }
  setAttribute(name, value) { this[name] = value; }
  querySelectorAll(tag) {
    return this.children.flatMap(n => [...(n.tag === tag ? [n] : []), ...n.querySelectorAll(tag)]);
  }
  querySelector(tag) { return this.querySelectorAll(tag)[0]; }
  async fire(name) { await this.events[name]({preventDefault() {}}); }
}
const elements = new Map();
const $ = (id) => {
  if (!elements.has(id)) elements.set(id, new Element());
  return elements.get(id);
};
$("lang").value = "pl";
const baseline = "iuris-ribbon-refined-production";
const other = "iuris-moving-mouth";
let picked = [];
let state = {busy: false, jobs: [], error: ""};
let pollFailure = false;
let rejectStart = false;
let suggestionNumber = 0;
const listeners = {};
const session = new Map();
let ws = {revision:0, persistent:true, editor:{lang:"pl", defaults:null, profiles:{}, output:"", draft:[], queued:[]}};
const scenario = process.argv[3];
const requests = [];
const timers = [];
const browsePath = "/local/ parent with spaces ";
const pickedAudio = browsePath + "/ leading audio.wav";
const context = {
  document: {documentElement: {}, getElementById: $, createElement: tag => new Element(tag), querySelectorAll: () => []},
  window: {location: {hash: "#test-token"}, setTimeout: (callback) => timers.push(callback), confirm: () => true,
    sessionStorage:{getItem:k => session.get(k), setItem:(k,v) => session.set(k,v)},
    addEventListener: (name, fn) => { listeners[name] = fn; }},
  fetch: async (path, options) => {
    requests.push({path, options});
    if (path === "/api/state" && pollFailure) throw new Error("controlled connection loss");
    let data = state;
    let ok = true;
    if (path === "/api/history") data = [];
    if (path === "/api/clear-results") {
      assert.deepEqual(JSON.parse(options.body), {revision:ws.revision, index:null});
      state = {busy:false, jobs:[], error:""};
      data = {revision:++ws.revision, state, history:[]};
    }
    if (path === "/api/reveal") data = {foreground:false};
    assert.equal(options.headers["X-Waveform-Token"], "test-token");
    if (path === "/api/workspace") {
      if (options.method === "POST") {
        const body = JSON.parse(options.body);
        assert.equal(body.revision, ws.revision);
        ws = {revision:ws.revision+1, editor:body.editor, persistent:true};
      }
      data = JSON.parse(JSON.stringify(ws));
    }
    if (path === "/api/storage") data = {free:80, output:20, scratch:23, required:53, reserve:10};
    if (path === "/api/drop-match") data = {paths:[pickedAudio]};
    if (path === "/api/pick-folder") {
      if (scenario === "paths") throw new Error("unavailable");
      data = {paths:["D:\\New folder"]};
    }
    if (path === "/api/presets") data = {
      presets: [other, baseline, "ribbon-aurora"], baseline, native_picker: true,
      colors: {[baseline]: "#C7E6EC", [other]: "#111122", "ribbon-aurora": "#00AEEF"}
    };
    if (path === "/api/pick-audio") {
      assert.equal(options.method, "POST");
      if (scenario === "picker-busy") throw new Error("queue or file picker already active");
      data = {paths: picked};
    }
    if (path.startsWith("/api/output-suggestion")) data = scenario === "installed-output" ? {
      output_parent: "/Dane Łódź/output",
      output_root: `/Dane Łódź/output/readable pair -- ${++suggestionNumber}`
    } : {output_parent: "", output_root: ""};
    if (path.startsWith("/api/browse")) data = {
      path: browsePath, parent: "/local", entries: [
        {name: " leading audio.wav", path: pickedAudio, directory: false},
        {name: "z.mp3", path: browsePath + "/z.mp3", directory: false}
      ]
    };
    if (path === "/api/start" && rejectStart) { data = {error: "output already exists"}; ok = false; }
    if (path === "/api/start" && ok) {
      ws.revision++;
      data = {busy:true, jobs:[], error:""};
      if (scenario === "installed-output") data.busy = false;
    }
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
    assert.match($("queue-error").textContent, /one job failed/);
    assert.match(allText($("jobs")), /Check the audio/);
    pollFailure = false;
    await tick(); // first good response must clear only the connection alert
    assert.equal($("connection-error").hidden, true);
    assert.equal($("connection-error").textContent, "");
    assert.equal($("settings").disabled, running);
    assert.match($("queue-error").textContent, /one job failed/);
    assert.match(allText($("jobs")), /failure.log/);
    state = {busy: false, error: "", jobs: []};
    await tick();
    assert.equal($("settings").disabled, false);
  } else if (scenario === "reconnect-validation") {
    picked = [pickedAudio];
    await $("add-one").fire("click");
    $("output-root").value = "/local/out";
    await $("enqueue").fire("click");
    rejectStart = true;
    await $("render-form").fire("submit");
    assert.match($("error").textContent, /output already exists/);
    state.error = "previous queue had a failed job";
    pollFailure = true; await tick();
    pollFailure = false; await tick();
    assert.equal($("connection-error").hidden, true);
    assert.match($("error").textContent, /output already exists/);
    assert.equal($("queue-error").textContent, state.error);
  } else if (scenario === "paths") {
    const paths = ["/local/ leading audio.wav ", "/local/żółć.mp3"];
    picked = paths;
    await $("add-files").fire("click");
    await $("browse-output").fire("click");
    $("folder-name").value = " new output \t";
    await $("choose-output").fire("click");
    const previous = browsePath + "/ new output \t";
    assert.equal($("output-root").value, previous);
    $("folder-name").value = " \t ";
    await $("choose-output").fire("click");
    assert.equal($("output-root").value, previous);
    assert.equal($("browse-error").hidden, false);
    $("output-root").value = " \t ";
    await $("enqueue").fire("click");
    await $("render-form").fire("submit");
    assert.ok(!requests.some(r => r.path === "/api/start"));
    $("output-root").value = previous;
    await $("render-form").fire("submit");
    const sent = JSON.parse(requests.find(r => r.path === "/api/start").options.body);
    assert.deepEqual(sent.jobs.map(j => j.audio), paths);
    assert.equal(sent.output_root, previous);
  } else if (scenario === "aurora") {
    const paths = ["/local/blue.wav", "/local/gold.wav"];
    picked = paths;
    await $("add-files").fire("click");
    const colors = ["#00AEEF", "#F2C55B"];
    for (const [index, color] of colors.entries()) {
      const row = $("rows").children[index];
      const style = row.querySelector("select");
      const option = style.querySelectorAll("option").find(o => o.textContent === "Ribbon Aurora");
      assert.equal(option.value, "ribbon-aurora");
      style.value = option.value;
      await style.fire("change");
      const field = row.querySelector("input");
      field.value = color;
      await field.fire("input");
    }
    $("output-root").value = "/out";
    await $("enqueue").fire("click");
    await $("render-form").fire("submit");
    const sent = JSON.parse(requests.find(r => r.path === "/api/start").options.body);
    assert.deepEqual(sent.jobs, paths.map((audio, index) => (
      {audio, preset: "ribbon-aurora", color: colors[index]}
    )));
  } else if (scenario === "backlog") {
    picked = Array.from({length: 52}, (_, i) => "/local/źródło " + i + ".wav");
    const paths = [...picked, pickedAudio];
    await $("add-files").fire("click");
    picked = [pickedAudio];
    await $("add-one").fire("click");
    picked = [];
    await $("add-files").fire("click"); // cancelled, no lost or extra rows
    assert.deepEqual(requests.filter(r => r.path === "/api/pick-audio").map(r => JSON.parse(r.options.body)),
      [{multiple:true}, {multiple:false}, {multiple:true}]);
    assert.equal($("rows").children.length, 53);
    const row = i => $("rows").children[i];
    assert.equal(row(0).querySelector("select").value, baseline);
    const style = row(1).querySelector("select");
    style.value = other;
    await style.fire("change");
    const color = row(1).querySelector("input");
    assert.equal(color.value, "#111122");
    color.value = "#aabbcc";
    await color.fire("input");
    $("lang").value = "en";
    await $("lang").fire("change");
    await row(1).querySelectorAll("button").find(b => b.textContent === "↑").fire("click");
    $("output-root").value = "/out";
    await $("enqueue").fire("click");
    assert.equal($("accepted-rows").children.length, 53);
    await $("render-form").fire("submit");
    const sent = JSON.parse(requests.find(r => r.path === "/api/start").options.body);
    assert.deepEqual(sent.jobs[0], {audio: paths[1], preset: other, color: "#AABBCC"});
    assert.deepEqual(sent.jobs[1], {audio: paths[0], preset: baseline});
    assert.deepEqual(sent.jobs.slice(2), paths.slice(2).map(audio => ({audio, preset: baseline})));
  } else if (scenario === "fallback") {
    await $("browse-files").fire("click");
    $("all-files").checked = true;
    await $("all-files").fire("change");
    await $("choose-files").fire("click");
    assert.equal($("rows").children.length, 2);
    const color = $("defaults").querySelectorAll("input")[1];
    color.value = "#bf5680";
    await color.fire("input");
    await $("apply").fire("click");
    assert.equal($("rows").children[0].querySelector("input").value, "#BF5680");
    await $("rows").children[0].querySelector("button").fire("click");
    assert.equal($("rows").children[0].querySelector("input").value, "#C7E6EC");
    await $("rows").children[0].querySelectorAll("button").find(b => b.textContent === "×").fire("click");
    assert.equal($("rows").children.length, 1);
    $("output-root").value = "/out";
    await $("enqueue").fire("click");
    await $("render-form").fire("submit");
    const sent = JSON.parse(requests.find(r => r.path === "/api/start").options.body);
    assert.deepEqual(sent.jobs, [{audio: browsePath + "/z.mp3", preset: baseline, color:"#BF5680"}]);
  } else if (scenario === "installed-output") {
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 1");
    assert.equal($("suggest-output").hidden, false);
    const custom = "/Własny żółć/ dokładny wynik ";
    $("output-root").value = custom;
    picked = [pickedAudio];
    await $("add-one").fire("click");
    await $("defaults").querySelector("select").fire("change");
    assert.equal($("output-root").value, custom);
    await $("enqueue").fire("click");
    await $("render-form").fire("submit");
    assert.equal(JSON.parse(requests.find(r => r.path === "/api/start").options.body).output_root, custom);
    await $("suggest-output").fire("click");
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 2");
    state = {busy: true, jobs: [], error: ""}; await tick();
    state = {busy: false, jobs: [], error: ""}; await tick(); await flush();
    assert.equal($("output-root").value, "/Dane Łódź/output/readable pair -- 3", "new child after queue");
  } else if (scenario === "picker-busy") {
    for (const id of ["add-files","add-one"]) {
      await $(id).fire("click");
      assert.equal($("browse-error").hidden, true);
      assert.equal($("browse-tip").textContent, "Wybierz pliki poniżej.");
      assert.equal($("entries").querySelectorAll("input").length, 2);
      await $("browse-close").fire("click");
    }
  } else if (scenario === "drop-first") {
    let prevented = false;
    context.window.confirm = () => {throw Error("unexpected browser dialog");};
    await listeners.drop({preventDefault(){prevented=true;},dataTransfer:{types:["Files"],
      files:[{name:"voice.wav",size:720000000,lastModified:456,toJSON(){throw Error("no upload");}}]}});
    assert.equal(prevented, true);
    assert.equal(requests.filter(r=>r.path==="/api/pick-folder").length, 1);
    assert.equal($("rows").children.length, 1);
    assert.equal(ws.editor.draft[0].audio, pickedAudio);
    assert.ok(requests.every(r => !r.options.body || r.options.body.length < 1024));
  } else if (scenario === "staged") {
    $("preview").checked = true;
    await $("preview").fire("change");
    assert.match($("formats").textContent, /MP4/);
    await $("defaults").querySelectorAll("button").find(b => b.className === "brand-1").fire("click");
    await $("save-profile").fire("click");
    $("saved-name").value = "   ";
    await $("name-form").fire("submit");
    assert.equal($("name-error").hidden, false);
    await $("cancel-name").fire("click");
    assert.equal($("name-dialog").hidden, true);
    assert.deepEqual(Object.keys(ws.editor.profiles), []);
    await $("save-profile").fire("click");
    assert.equal($("name-error").hidden, true);
    $("saved-name").value = " Damian ";
    await $("name-form").fire("submit");
    picked = [pickedAudio, pickedAudio];
    await $("add-files").fire("click");
    assert.equal(ws.editor.profiles.Damian.color, "#00AEEF");
    assert.equal(ws.editor.profiles.Damian.preview, true);
    $("preview").checked = false;
    await $("save-profile").fire("click");
    assert.equal($("saved-name").value, "Damian");
    context.window.confirm = () => false;
    await $("name-form").fire("submit");
    assert.equal($("name-dialog").hidden, false);
    assert.equal(ws.editor.profiles.Damian.preview, true);
    await $("cancel-name").fire("click");
    context.window.confirm = () => true;
    await $("profiles").fire("change");
    assert.equal($("preview").checked, true);
    assert.equal($("rows").querySelectorAll("small").filter(n => !n.hidden).length, 2);
    await $("browse-output").fire("click");
    assert.equal($("output-root").value, "D:\\New folder\\Waveform");
    await $("render-form").fire("submit");
    assert.ok(!requests.some(r => r.path === "/api/start"));
    await $("enqueue").fire("click");
    assert.equal(ws.editor.queued.length, 2);
    assert.equal(ws.editor.draft.length, 0);
    assert.match($("duplicates").textContent, /1$/);
    assert.match($("storage").textContent, /85.9 GB/);
    await $("save-plan").fire("click");
    $("saved-name").value = "Damian";
    await $("name-form").fire("submit");
    assert.equal($("name-dialog").hidden, true);
    await $("new-plan").fire("click");
    assert.equal(ws.editor.queued.length, 0);
    assert.equal(ws.editor.plans.Damian.queued.length, 2);
    timers.length = 0;
    vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), context);
    await flush();
    $("plans").value = "Damian";
    await $("load-plan").fire("click");
    assert.equal(ws.editor.queued.length, 2);
    assert.equal(ws.editor.queued[0].audio, pickedAudio);
    assert.equal(ws.editor.output, "D:\\New folder\\Waveform");
    assert.equal($("accepted-rows").children.length, 2);
    await $("render-form").fire("submit");
    assert.equal($("render-form").hidden, true);
    state = {busy:true, jobs:[{audio:pickedAudio, preset:baseline, state:"RUNNING", percent:42}]};
    await tick();
    assert.equal($("progress").value, 42);
    state.busy = false;
    state.jobs[0].state = "SUCCEEDED";
    state.jobs[0].mov = "verified.mov";
    await tick();
    const reveal = $("jobs").querySelector("button");
    const status = $("jobs").querySelector("small");
    const opening = reveal.fire("click");
    assert.match(status.textContent, /Otwieram/);
    await opening;
    assert.equal(status.textContent, "");
    assert.equal($("jobs").querySelector("button"), reveal);
    assert.equal($("progress").value, 100);
    state.jobs[0].state = "FAILED";
    await tick();
    assert.equal($("progress-box").hidden, true);
    await $("copy-queue").fire("click");
    assert.equal($("rows").children.length, 1);
    await $("forget-all").fire("click");
    assert.equal($("run-tab").disabled, true);
    assert.equal(ws.editor.plans.Damian.queued.length, 2);
    await $("clear").fire("click");
    await $("edit-tab").fire("click");
    timers.length = 0;
    vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), context);
    await flush();
    assert.equal($("render-form").hidden, false);
    assert.equal($("preview").checked, true);
    await $("add-files").fire("click");
    assert.equal($("rows").children.length, 2);
    await listeners.drop({preventDefault(){}, dataTransfer:{types:["Files"],
      files:[{name:"voice.wav",size:700000000,lastModified:456,
        get stream(){throw Error("no media reads");},private:"unused"}]}});
    assert.equal($("rows").children.length, 3);
    assert.deepEqual(JSON.parse(requests.find(r=>r.path==="/api/drop-match").options.body).files,
      [{name:"voice.wav",size:700000000,modified:456}]);
    assert.ok(requests.find(r=>r.path==="/api/drop-match").options.body.length < 512);
  } else { throw new Error("unknown scenario: " + scenario); }
  console.log("PASSED " + scenario);
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
