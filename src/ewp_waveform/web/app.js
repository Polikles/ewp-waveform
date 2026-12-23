"use strict";
(() => {
  const token = window.location.hash.slice(1);
  const $ = id => document.getElementById(id);
  const t = (pl, en) => $("lang").value === "en" ? en : pl;
  const draft = [];
  const defaults = {};
  let catalog, connected = false, picking = false, submitting = false;
  let state = {jobs: [], busy: false}, lastJobs = "", suggestedRoot = "";
  let suggestionRequest = 0, generation = 0;
  const fileName = path => path.split(/[\\/]/).pop();
  const hex = /^#[0-9a-f]{6}$/i;

  async function api(path, body) {
    const response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: {"X-Waveform-Token": token, ...(body ? {"Content-Type": "application/json"} : {})},
      ...(body ? {body: JSON.stringify(body)} : {}), cache: "no-store"
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
    return data;
  }
  function showError(id, message) {
    $(id).textContent = message || "";
    $(id).hidden = !message;
  }
  function add(parent, tag, text = "", className = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    parent.append(node);
    return node;
  }
  function action(parent, label, title, run) {
    const button = add(parent, "button", label);
    button.type = "button";
    button.title = title;
    button.setAttribute("aria-label", title);
    button.addEventListener("click", run);
    return button;
  }
  function controls() {
    $("settings").disabled = !connected || state.busy || submitting || picking;
    $("start").disabled = $("apply").disabled = !draft.length;
    $("clear").hidden = !draft.length;
    $("empty").hidden = !!draft.length;
    $("count").textContent = String(draft.length);
    $("connection").dataset.ok = String(connected);
    $("connection").textContent = !connected ? t("Brak połączenia", "Offline")
      : picking ? t("Wybór plików", "Selecting files") : t("Lokalnie", "Local");
  }
  function showDestination() {
    const root = $("output-root").value;
    $("output-root").title = root;
    $("output-name").textContent = fileName(root);
    $("output-name").hidden = !root;
  }
  async function suggestOutput(force = false) {
    const previous = $("output-root").value;
    if (!force && previous && previous !== suggestedRoot) return;
    const request = ++suggestionRequest;
    try {
      const data = await api("/api/output-suggestion?mode=queue");
      if (request !== suggestionRequest) return;
      $("suggest-output").hidden = !data.output_parent;
      if (data.output_root && $("output-root").value === previous) {
        $("output-root").value = suggestedRoot = data.output_root;
        showDestination();
      }
    } catch (error) {
      if (request === suggestionRequest) showError("error", error.message);
    }
  }

  function presetName(name) {
    if (name === catalog.baseline) return t("Refined Ribbon · wzorzec", "Refined Ribbon · baseline");
    return name.replace(/^iuris-/, "").split("-").map(s => s[0].toUpperCase() + s.slice(1)).join(" ");
  }
  function appearance(parent, job) {
    const label = add(parent, "label", "", "style-field");
    add(label, "span", t("Styl", "Style"), "caption");
    const style = add(label, "select");
    const option = (group, id) => {
      const item = add(group, "option", presetName(id));
      item.value = item.title = id;
    };
    option(style, catalog.baseline);
    const others = add(style, "optgroup");
    others.label = t("Pozostałe style · testowe", "Other styles · test");
    for (const id of catalog.presets) if (id !== catalog.baseline) option(others, id);
    style.value = style.title = job.preset;
    const field = add(parent, "div", "", "color-field");
    add(field, "span", t("Kolor fali", "Wave color"), "caption");
    const group = add(field, "div", "", "color");
    const swatch = add(group, "input");
    swatch.type = "color";
    swatch.setAttribute("aria-label", t("Wybierz kolor", "Pick color"));
    const code = add(group, "input");
    code.type = "text";
    code.pattern = "#[0-9A-Fa-f]{6}";
    code.required = true;
    code.maxLength = 7;
    code.setAttribute("aria-label", t("Kod koloru", "Hex color"));
    const reset = action(group, "↺", t("Przywróć kolor stylu", "Restore preset color"), () => {
      delete job.color;
      refresh();
    });
    function refresh() {
      const color = job.color ?? catalog.colors[job.preset];
      if (hex.test(color)) swatch.value = color;
      code.value = color;
      reset.disabled = job.color === undefined;
    }
    style.addEventListener("change", () => {
      job.preset = style.title = style.value;
      refresh();
    });
    swatch.addEventListener("input", () => {
      job.color = swatch.value.toUpperCase();
      refresh();
    });
    code.addEventListener("input", () => {
      job.color = code.value.toUpperCase();
      if (hex.test(job.color)) swatch.value = job.color;
      reset.disabled = false;
    });
    refresh();
  }
  function drawRows() {
    const rows = $("rows");
    rows.replaceChildren();
    draft.forEach((job, i) => {
      const row = add(rows, "article", "", "row");
      add(row, "span", String(i + 1).padStart(2, "0"), "index");
      const file = add(row, "div", "", "filename");
      const name = fileName(job.audio);
      file.title = job.audio;
      add(file, "strong", name);
      add(file, "span", job.audio.slice(0, -name.length));
      appearance(row, job);
      const actions = add(row, "div", "", "actions");
      const move = offset => {
        draft.splice(i + offset, 0, draft.splice(i, 1)[0]);
        drawRows();
        $("rows").children[i + offset].querySelector("select").focus();
      };
      action(actions, "↑", t("W górę", "Move up"), () => move(-1)).disabled = !i;
      action(actions, "↓", t("W dół", "Move down"), () => move(1)).disabled = i === draft.length - 1;
      action(actions, "×", t("Usuń z kolejki", "Remove from queue") + " · " + name, () => {
        draft.splice(i, 1);
        drawRows();
      }).className = "danger";
    });
    controls();
  }
  function appendFiles(paths) {
    if (!paths.length) return;
    for (const audio of paths) draft.push({audio, ...defaults});
    drawRows();
  }
  $("clear").addEventListener("click", () => {
    if (draft.length > 1 && !window.confirm(t("Usunąć wszystkie pozycje z kolejki?", "Clear the entire queue?"))) return;
    draft.length = 0;
    drawRows();
  });
  $("apply").addEventListener("click", () => {
    if (!hex.test(defaults.color ?? catalog.colors[defaults.preset])) {
      $("render-form").reportValidity();
      return;
    }
    for (const job of draft) {
      delete job.color;
      Object.assign(job, defaults);
    }
    drawRows();
  });
  $("suggest-output").addEventListener("click", () => suggestOutput(true));
  $("output-root").addEventListener("input", showDestination);

  // The desktop dialog and the local fallback return names only. Never read a File or Blob.
  let target, directory = "", parent = "", audioDirectory = "", outputDirectory = "";
  let browseRequest = 0, choices = [];
  function selectionCount() {
    const n = choices.filter(item => item.checked).length;
    $("all-files").checked = !!n && n === choices.length;
    $("all-files").indeterminate = !!n && n !== choices.length;
    $("choose-files").disabled = !n;
    $("choose-files").textContent = t("Dodaj", "Add") + " (" + n + ")";
  }
  async function browse(path) {
    const request = ++browseRequest;
    showError("browse-error", "");
    $("choose-output").disabled = true;
    $("entries").replaceChildren();
    choices = [];
    selectionCount();
    try {
      const data = await api("/api/browse?path=" + encodeURIComponent(path));
      if (request !== browseRequest) return;
      directory = data.path;
      parent = data.parent;
      $("browse-path").value = directory;
      $("browse-up").disabled = directory === parent;
      $("choose-output").disabled = false;
      if (target === "output") outputDirectory = directory;
      else audioDirectory = directory;
      for (const entry of data.entries) {
        if (entry.directory) {
          action($("entries"), "›  " + entry.name, entry.path, () => browse(entry.path));
        } else if (target === "one") {
          action($("entries"), entry.name, entry.path, () => {
            appendFiles([entry.path]);
            $("browser").close();
          });
        } else if (target === "many") {
          const label = add($("entries"), "label");
          const item = add(label, "input");
          item.type = "checkbox";
          item.value = entry.path;
          choices.push(item);
          item.addEventListener("change", selectionCount);
          add(label, "span", entry.name);
        }
      }
      if (!$("entries").children.length) add($("entries"), "p", t("Pusty folder", "Empty folder"), "hint");
    } catch (error) {
      if (request === browseRequest) showError("browse-error", error.message);
    }
  }
  function openBrowser(mode) {
    target = mode;
    const output = mode === "output";
    $("browser-title").textContent = output ? t("Nowy folder wyników", "New output folder")
      : mode === "many" ? t("Dodaj pliki", "Add files") : t("Dodaj kolejny", "Add another");
    $("selection").hidden = mode !== "many";
    $("new-folder").hidden = !output;
    if (output) {
      const path = $("output-root").value;
      const name = fileName(path);
      $("folder-name").value = name || "Waveform";
      if (!outputDirectory && name) outputDirectory = path.slice(0, -name.length).replace(/([^:])[/\\]$/, "$1");
    }
    $("browser").showModal();
    return browse(output ? outputDirectory || audioDirectory : audioDirectory);
  }
  async function pick(multiple) {
    if (picking || submitting || state.busy || !connected) return;
    if (!catalog.native_picker) return openBrowser(multiple ? "many" : "one");
    picking = true;
    controls();
    try {
      const {paths} = await api("/api/pick-audio", {multiple});
      appendFiles(paths);
    } catch (error) {
      await openBrowser(multiple ? "many" : "one");
      showError("browse-error", error.message + " " + t("Wybierz pliki poniżej.", "Choose files below."));
    } finally { picking = false; controls(); }
  }
  $("add-files").addEventListener("click", () => pick(true));
  $("add-one").addEventListener("click", () => pick(false));
  $("browse-files").addEventListener("click", () => openBrowser("many"));
  $("browse-output").addEventListener("click", () => openBrowser("output"));
  $("all-files").addEventListener("change", () => {
    for (const item of choices) item.checked = $("all-files").checked;
    selectionCount();
  });
  $("choose-files").addEventListener("click", () => {
    appendFiles(choices.filter(item => item.checked).map(item => item.value));
    $("browser").close();
  });
  $("browse-close").addEventListener("click", () => $("browser").close());
  $("browse-go").addEventListener("click", () => browse($("browse-path").value));
  $("browse-path").addEventListener("keydown", event => {
    if (event.key === "Enter") { event.preventDefault(); browse($("browse-path").value); }
  });
  $("browse-up").addEventListener("click", () => browse(parent));
  $("choose-output").addEventListener("click", () => {
    const name = $("folder-name").value;
    if (!name.trim() || name === "." || name === ".." || /[/\\]/.test(name)) {
      showError("browse-error", t("Podaj nazwę nowego folderu.", "Enter a new folder name."));
      return;
    }
    const separator = directory.includes("\\") ? "\\" : "/";
    $("output-root").value = directory.replace(/[/\\]$/, "") + separator + name;
    showDestination();
    $("browser").close();
    $("output-root").focus();
  });

  function render(next) {
    const finished = state.busy && !next.busy;
    state = next;
    controls();
    $("render-form").hidden = state.busy;
    $("results").dataset.busy = String(state.busy);
    $("results").hidden = !state.jobs.length;
    if (finished) suggestOutput();
    if (state.error) showError("error", state.error);
    const jobs = state.jobs;
    const count = key => jobs.filter(job => job.state === key).length;
    const active = jobs.findIndex(job => job.state === "RUNNING");
    const labels = {
      QUEUED: t("Oczekuje", "Queued"), RUNNING: t("Renderowanie", "Rendering"),
      SUCCEEDED: t("Gotowe", "Succeeded"), FAILED: t("Błąd", "Failed"),
      NOT_ATTEMPTED: t("Pominięte", "Not attempted")
    };
    $("active").textContent = state.busy
      ? (active < 0 ? t("Przygotowanie kolejki", "Preparing queue")
        : labels.RUNNING + " " + (active + 1) + "/" + jobs.length + " · " + fileName(jobs[active].audio))
      : t("Wyniki ostatniej kolejki", "Last queue results");
    $("summary").textContent = ["SUCCEEDED", "FAILED", "NOT_ATTEMPTED"].map(k => labels[k] + " " + count(k)).join(" · ");
    $("batch-output").textContent = state.output_root || "";
    const serialized = JSON.stringify(jobs);
    if (lastJobs === serialized) return;
    lastJobs = serialized;
    const expanded = Array.from($("jobs").querySelectorAll("details")).map(el => el.open);
    $("jobs").replaceChildren();
    jobs.forEach((job, i) => {
      const card = add($("jobs"), "article", "", "job");
      const title = add(card, "div", "", "job-title");
      add(title, "strong", (i + 1) + ". " + fileName(job.audio)).title = job.audio;
      add(title, "span", labels[job.state], "state").dataset.state = job.state;
      add(card, "p", presetName(job.preset) + " · " + (job.color || catalog.colors[job.preset]), "hint");
      if (job.error) add(card, "p", job.error, "error");
      const details = add(card, "details");
      details.open = !!expanded[i];
      add(details, "summary", t("Ścieżki plików", "File paths"));
      for (const path of [job.audio, job.mov, job.result_json, job.log_path]) {
        if (path) add(details, "code", path, "path");
      }
    });
  }
  async function poll() {
    const request = generation;
    try {
      const data = await api("/api/state");
      if (request !== generation || submitting) return;
      connected = true;
      showError("connection-error", "");
      render(data);
    } catch (error) {
      if (request !== generation) return;
      connected = false;
      controls();
      showError("connection-error", t("Utracono połączenie. Renderowanie może trwać. ", "Connection lost. Rendering may continue. ") + error.message);
    } finally { window.setTimeout(poll, 500); }
  }
  $("render-form").addEventListener("submit", async event => {
    event.preventDefault();
    if (state.busy || submitting || picking || !connected) return;
    const output_root = $("output-root").value;
    if (!draft.length || !output_root.trim()) {
      showError("error", t("Dodaj nagrania i wybierz nowy folder wyników.", "Choose recordings and a fresh output folder."));
      return;
    }
    submitting = true;
    generation++;
    controls();
    showError("error", "");
    try {
      const accepted = await api("/api/start", {jobs: draft, output_root});
      draft.length = 0;
      drawRows();
      render(accepted);
    } catch (error) {
      showError("error", error.message);
    } finally {
      submitting = false;
      generation++;
      controls();
    }
  });
  function translate() {
    document.documentElement.lang = $("lang").value;
    for (const node of document.querySelectorAll("[data-en]")) {
      node.dataset.pl ??= node.textContent;
      node.textContent = t(node.dataset.pl, node.dataset.en);
    }
    $("output-root").placeholder = t("Nowy folder wyników", "New output folder");
    if (catalog) {
      $("defaults").replaceChildren();
      appearance($("defaults"), defaults);
      drawRows();
      lastJobs = "";
      render(state);
    }
  }
  $("lang").addEventListener("change", translate);
  async function init() {
    if (!token) {
      showError("error", t("Otwórz pełny adres z terminala razem z #token.", "Open the full terminal URL including #token."));
      return;
    }
    try {
      catalog = await api("/api/presets");
      defaults.preset = catalog.baseline;
      translate();
      await suggestOutput();
      poll();
    } catch (error) { showError("error", error.message); }
  }
  init();
})();
