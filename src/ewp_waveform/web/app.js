"use strict";
(() => {
  // The fragment is not sent in HTTP requests or referrers. Keep the token out of DOM text.
  const token = window.location.hash.slice(1);
  const $ = (id) => document.getElementById(id);
  let busy = false;
  let submitting = false;
  let connected = false;
  let target = "";
  let directory = "";
  let parent = "";
  let lastJobs = "";
  let suggestedRoot = "";

  async function suggestOutput(force = false) {
    const previous = $("output-root").value;
    if (!force && previous && previous !== suggestedRoot) return;
    try {
      const first = encodeURIComponent($("preset-1").value);
      const second = encodeURIComponent($("preset-2").value);
      const data = await api(`/api/output-suggestion?first=${first}&second=${second}`);
      $("suggest-output").hidden = !data.output_parent;
      $("output-default").textContent = data.output_parent ? `Default parent: ${data.output_parent}. The suggested child is not created until Start.` : "";
      if (data.output_root && $("output-root").value === previous) {
        suggestedRoot = data.output_root;
        $("output-root").value = suggestedRoot;
      }
    } catch (error) { showError("error", error.message); }
  }

  function showError(id, message) {
    $(id).textContent = message || "";
    $(id).hidden = !message;
  }
  async function api(path, body) {
    const response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: { "X-Waveform-Token": token, ...(body === undefined ? {} : {"Content-Type": "application/json"}) },
      ...(body === undefined ? {} : {body: JSON.stringify(body)}),
      cache: "no-store"
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Local service returned ${response.status}`);
    return data;
  }
  function controls() { $("settings").disabled = !connected || busy || submitting; }
  function addText(parentNode, tag, text, className) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    parentNode.append(node);
    return node;
  }
  function render(state) {
    const finished = busy && !state.busy;
    busy = state.busy;
    controls();
    const jobs = state.jobs || [];
    const count = (name) => jobs.filter((job) => job.state === name).length;
    $("summary").textContent = jobs.length ? `${count("SUCCEEDED")} succeeded · ${count("FAILED")} failed · ${count("NOT_ATTEMPTED")} not attempted` : "No jobs started";
    const active = jobs.find((job) => job.state === "RUNNING");
    $("active").textContent = busy ? (active ? `Rendering: ${active.audio} · ${active.preset}` : "Preparing the sequential queue…") : jobs.length ? "Queue finished. Use a fresh output directory for another run." : "Ready when you are.";
    $("batch-output").textContent = state.output_root ? `Output and local logs: ${state.output_root}` : "";
    if (finished) suggestOutput();
    if (state.error) showError("error", state.error);
    const serialized = JSON.stringify(jobs);
    if (serialized !== lastJobs && jobs.length) {
      lastJobs = serialized;
      $("jobs").replaceChildren();
      jobs.forEach((job, index) => {
        const card = addText($("jobs"), "article", "", "job");
        const title = addText(card, "div", "", "job-title");
        addText(title, "strong", `${String(index + 1).padStart(2, "0")}  ${job.audio}`);
        const badge = addText(title, "span", job.state.replaceAll("_", " "), "state");
        badge.dataset.state = job.state;
        addText(card, "p", `Preset: ${job.preset}`, "hint");
        if (job.error) addText(card, "p", job.error, "error");
        for (const [label, path] of [["Validated transparent ProRes 4444 MOV", job.mov], ["Schema-valid result JSON", job.result_json]]) {
          if (path) { addText(card, "span", label, "path-label"); addText(card, "code", path, "path"); }
        }
      });
    }
  }
  async function poll() {
    try {
      const state = await api("/api/state");
      connected = true;
      $("connection").textContent = "Connected to the local service. State refreshes every 0.5 seconds.";
      showError("connection-error", "");
      render(state);
    } catch (error) {
      connected = false;
      controls();
      $("connection").textContent = "Connection lost. The render may still be running; do not start a duplicate. Reopen the URL printed by the terminal.";
      showError("connection-error", error.message);
    } finally { window.setTimeout(poll, 500); }
  }
  $("render-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy || submitting) return;
    submitting = true;
    controls();
    showError("error", "");
    try {
      const paths = ["audio-1", "audio-2", "output-root"].map((id) => $(id).value);
      if (paths.some((path) => !path.trim())) throw new Error("Enter both audio paths and a fresh output directory.");
      render(await api("/api/start", {
        jobs: [1, 2].map((i) => ({audio: paths[i - 1], preset: $(`preset-${i}`).value})),
        output_root: paths[2]
      }));
    } catch (error) { showError("error", error.message); }
    finally { submitting = false; controls(); }
  });
  async function browse(path) {
    showError("browse-error", "");
    try {
      const data = await api(`/api/browse?path=${encodeURIComponent(path)}`);
      directory = data.path;
      parent = data.parent;
      $("browse-path").value = directory;
      $("entries").replaceChildren();
      for (const entry of data.entries) {
        if (target === "output-root" && !entry.directory) continue;
        const button = addText($("entries"), "button", `${entry.directory ? "Folder" : "Audio"}  ·  ${entry.name}`);
        button.type = "button";
        button.addEventListener("click", () => {
          if (entry.directory) browse(entry.path);
          else { $(target).value = entry.path; $("browser").close(); $(target).focus(); }
        });
      }
      if (!$("entries").children.length) addText($("entries"), "p", "No matching files or folders in this directory.", "muted");
    } catch (error) { showError("browse-error", error.message); }
  }
  document.querySelectorAll("[data-browse]").forEach((button) => {
    button.addEventListener("click", () => {
      target = button.dataset.browse;
      const output = target === "output-root";
      $("browser-title").textContent = output ? "Choose a parent and a fresh output folder name" : "Choose a local WAV or MP3";
      $("new-folder").hidden = !output;
      $("browser").showModal();
      browse(directory);
    });
  });
  $("browse-close").addEventListener("click", () => $("browser").close());
  $("suggest-output").addEventListener("click", () => suggestOutput(true));
  for (const i of [1, 2]) $(`preset-${i}`).addEventListener("change", () => suggestOutput());
  $("browse-go").addEventListener("click", () => browse($("browse-path").value));
  $("browse-path").addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); browse($("browse-path").value); } });
  $("browse-up").addEventListener("click", () => browse(parent));
  $("choose-output").addEventListener("click", () => {
    const name = $("folder-name").value;
    if (!name.trim() || name === "." || name === ".." || /[/\\]/.test(name)) { showError("browse-error", "Enter one new folder name, without path separators."); return; }
    const separator = directory.includes("\\") ? "\\" : "/";
    $("output-root").value = directory.replace(/[/\\]$/, "") + separator + name;
    $("browser").close();
    $("output-root").focus();
  });
  async function init() {
    if (!token) { showError("error", "Missing local session token. Open the complete URL printed by the launch command, including its #fragment."); return; }
    try {
      const {presets} = await api("/api/presets");
      for (const i of [1, 2]) {
        for (const name of presets) { const option = addText($(`preset-${i}`), "option", name); option.value = name; }
        $(`preset-${i}`).value = presets.includes(i === 1 ? "iuris-ribbon-refined" : "iuris-moving-mouth") ? (i === 1 ? "iuris-ribbon-refined" : "iuris-moving-mouth") : presets[0];
      }
      await suggestOutput();
      poll();
    } catch (error) { showError("error", error.message); $("connection").textContent = "Could not load local presets. Check the terminal and reopen its launch URL."; }
  }
  init();
})();
