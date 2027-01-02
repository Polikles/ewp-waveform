"use strict";
(() => {
  const token = window.location.hash.slice(1);
  const $ = id => document.getElementById(id);
  const t = (pl, en) => $("lang").value === "en" ? en : pl;
  const draft = [];
  const queued = [];
  const brand = ["#F5F7FA", "#00AEEF", "#F2C55B", "#BF734D", "#8CFFB3", "#64D8D0"];
  const profiles = new Map();
  const plans = new Map();
  const gbPerGiB = 1024 ** 3 / 1e9;
  const viewKey = "ewp.waveform.tab";
  let history = [];
  function displayFormats() {
    $("formats").textContent = "CPU · ProRes 4444 · MOV + JSON" + ($("preview").checked ? " + MP4" : "");
  }
  let revision = 0, ready = false, saved = "", saving, tab = "edit", persistent = false;
  let planning = 0, currentProfile = "";
  const defaults = {};
  let catalog, connected = false, picking = false, submitting = false;
  let state = {jobs: [], busy: false}, lastJobs = "", suggestedRoot = "";
  let suggestionRequest = 0, generation = 0;
  const fileName = path => path.split(/[\\/]/).pop();
  const hex = /^#[0-9a-f]{6}$/i;
  const colorOf = job => job.color ?? catalog.colors[job.preset];
  const directoryOf = path => path.slice(0, -fileName(path).length).replace(/([^:])[/\\]$/, "$1");
  function settings() {
    return {reserve: Number($("reserve").value) / gbPerGiB, preview: !!$("preview").checked,
      idle_percent: Number($("idle-percent").value || 0)};
  }
  function planData() {
    return {defaults, draft, queued, output: $("output-root").value, ...settings()};
  }
  function editor() {
    return {...planData(), profiles:Object.fromEntries(profiles), plans:Object.fromEntries(plans), lang:$("lang").value};
  }
  function applySettings(item) {
    if (item.reserve != null) $("reserve").value = String(Math.ceil(item.reserve * gbPerGiB - 1e-8));
    if (item.preview != null) $("preview").checked = item.preview;
    if (item.idle_percent != null) $("idle-percent").value = String(item.idle_percent);
    displayFormats();
  }
  async function flush() {
    if (!ready || state.busy) return;
    if (saving) return saving;
    saving = (async () => {
      for (;;) {
        const next = JSON.stringify(editor());
        if (next === saved) break;
        const data = JSON.parse(next);
        if (!Number.isInteger(Number($("reserve").value)) || data.reserve < 10 || data.reserve > 1000000 ||
            [defaults,...draft,...queued].some(row => !hex.test(colorOf(row)))) {
          throw new Error(t("Popraw kolor lub rezerwę miejsca.", "Check the color or disk reserve."));
        }
        if (!Number.isInteger(data.idle_percent) || data.idle_percent < 0 || data.idle_percent > 15)
          throw new Error(t("Ruch w ciszy przyjmuje wartości od 0 do 15%.", "Choose quiet motion between 0 and 15%."));
        $("save-status").textContent = t("Zapisywanie…", "Saving…");
        const response = await api("/api/workspace", {revision, editor: data});
        revision = response.revision;
        saved = next;
      }
      showError("save-error", "");
      $("save-status").textContent = persistent ? t("Zapisano lokalnie", "Saved locally") : t("Tylko w sesji", "Session only");
    })();
    try { await saving; } finally { saving = undefined; }
  }
  async function changed(plan = false) {
    if (!ready || state.busy || submitting) return;
    markDuplicates();
    try {
      await flush();
      if (plan) await estimate();
    } catch (error) {
      $("save-status").textContent = t("Niezapisane zmiany", "Unsaved changes");
      showError("save-error", error.message);
    }
  }
  async function estimate() {
    const request = ++planning;
    $("storage").textContent = "";
    if (!queued.length || !$("output-root").value.trim() || state.busy) return;
    try {
      const data = await api("/api/storage", {revision});
      if (request !== planning) return;
      const gb = n => n > 0 && n * gbPerGiB < 0.1 ? "<0.1 GB" : (n * gbPerGiB).toFixed(1) + " GB";
      $("storage").className = data.required > data.free ? "error" : "hint";
      $("storage").textContent = t("Szacunek wyników ", "Estimated outputs ") + gb(data.output) +
        t(" · robocze ", " · working space ") + gb(data.scratch) + t(" · rezerwa ", " · reserve ") + gb(data.reserve) +
        t(" · wolne ", " · free ") + gb(data.free) +
        (data.unknown ? t(" · nieznany czas, po 8,6 GB na plik: ", " · unknown duration, 8.6 GB per file: ") + data.unknown : "") +
        (data.required > data.free ? t(" · Za mało miejsca", " · Insufficient space") : "");
    } catch (error) {
      if (request === planning) $("storage").textContent = error.message;
    }
  }
  function switchTab(value) {
    tab = value;
    try { window.sessionStorage.setItem(viewKey, tab); } catch { /* Storage may be disabled. */ }
    $("edit-tab").setAttribute("aria-pressed", String(tab === "edit"));
    $("run-tab").setAttribute("aria-pressed", String(tab === "run"));
    $("render-form").hidden = tab !== "edit";
    $("results").hidden = tab !== "run";
  }
  $("edit-tab").addEventListener("click", () => switchTab("edit"));
  $("run-tab").addEventListener("click", () => switchTab("run"));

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
    $("apply").disabled = $("enqueue").disabled = !draft.length;
    $("start").disabled = !queued.length || !!draft.length;
    $("approved").hidden = !queued.length;
    $("run-tab").disabled = !state.jobs.length;
    $("copy-queue").hidden = !state.jobs.length || state.busy;
    $("copy-queue").disabled = $("settings").disabled;
    $("forget-last").disabled = $("forget-all").disabled = $("settings").disabled || !state.jobs.length;
    $("working").hidden = !(submitting || picking || state.busy);
    $("working").textContent = picking ? t("Sprawdź okno wyboru w Windows…", "Check the Windows dialog…")
      : submitting ? t("Sprawdzam kolejkę…", "Checking queue…")
      : t("Trwa renderowanie. Nie zamykaj terminala.", "Rendering. Keep the terminal open.");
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
        const prior = !force && state.output_root && directoryOf(state.output_root);
        $("output-root").value = suggestedRoot = prior
          ? prior.replace(/[/\\]$/, "") + (prior.includes("\\") ? "\\" : "/") + fileName(data.output_root)
          : data.output_root;
        showDestination();
        await changed(true);
      }
    } catch (error) {
      if (request === suggestionRequest) showError("error", error.message);
    }
  }

  function presetName(name) {
    if (name === "ribbon-aurora") return "Ribbon Aurora";
    if (name === "ribbon-scaled") return t("Refined Ribbon · skalowany", "Refined Ribbon · scaled");
    if (name === "ribbon-centered") return t("Ribbon Centered · środek", "Ribbon Centered · center");
    if (name === catalog.baseline) return t("Refined Ribbon · wzorzec", "Refined Ribbon · baseline");
    return name.replace(/^iuris-/, "").split("-").map(s => s[0].toUpperCase() + s.slice(1)).join(" ");
  }
  function drawProfiles() {
    const select = $("profiles");
    select.replaceChildren();
    add(select, "option", t("Własne ustawienia", "Custom settings")).value = "";
    for (const name of profiles.keys()) add(select, "option", name).value = name;
    select.value = currentProfile;
    $("delete-profile").disabled = !currentProfile;
  }
  $("profiles").addEventListener("change", () => {
    currentProfile = $("profiles").value;
    if (profiles.has(currentProfile)) {
      delete defaults.color;
      const profile = profiles.get(currentProfile);
      defaults.preset = profile.preset;
      if (profile.color) defaults.color = profile.color;
      applySettings(profile);
      translate();
      changed(true);
    }
    drawProfiles();
  });
  function openNameDialog(kind) {
    if (!hex.test(colorOf(defaults))) return $("render-form").reportValidity();
    if (!$("render-form").reportValidity()) return;
    $("name-form").dataset.kind = kind;
    $("name-title").textContent = kind === "profile" ? t("Nazwa profilu", "Profile name") : t("Nazwa kolejki", "Queue name");
    $("saved-name").value = kind === "profile" ? currentProfile : $("plans").value;
    showError("name-error", "");
    $("name-dialog").showModal();
    $("saved-name").select();
  }
  $("save-profile").addEventListener("click", () => openNameDialog("profile"));
  $("save-plan").addEventListener("click", () => openNameDialog("plan"));
  $("cancel-name").addEventListener("click", () => $("name-dialog").close());
  $("name-form").addEventListener("submit", async event => {
    event.preventDefault();
    const name = $("saved-name").value.trim();
    if (!name || name.length > 80) {
      showError("name-error", t("Podaj nazwę do 80 znaków.", "Enter a name of up to 80 characters."));
      return;
    }
    if ($("name-form").dataset.kind === "profile") {
      if (profiles.has(name) && !window.confirm(t("Zastąpić zapisany profil?", "Replace saved profile?"))) return;
      profiles.set(name, {...defaults, ...settings()});
      currentProfile = name;
      drawProfiles();
    } else {
      if (plans.has(name) && !window.confirm(t("Zastąpić plan?", "Overwrite plan?"))) return;
      plans.set(name, JSON.parse(JSON.stringify(planData())));
      drawPlans(name);
    }
    $("name-dialog").close();
    await changed();
  });
  $("delete-profile").addEventListener("click", () => {
    if (!currentProfile || !window.confirm(t("Usunąć wybrany profil?", "Delete selected profile?"))) return;
    profiles.delete(currentProfile);
    currentProfile = "";
    drawProfiles();
    changed();
  });
  function planControls() {
    $("delete-plan").disabled = $("load-plan").disabled = !plans.has($("plans").value);
  }
  function drawPlans(selected = $("plans").value) {
    const select = $("plans");
    select.replaceChildren();
    add(select, "option", t("Zapisane kolejki", "Saved queues")).value = "";
    for (const name of plans.keys()) add(select, "option", name).value = name;
    select.value = plans.has(selected) ? selected : "";
    planControls();
  }
  $("plans").addEventListener("change", planControls);
  $("delete-plan").addEventListener("click", () => {
    if (!window.confirm(t("Usunąć zapisany plan? Pliki pozostaną na dysku.", "Delete saved plan? Files will stay on disk."))) return;
    plans.delete($("plans").value);
    drawPlans("");
    return changed();
  });
  async function replacePlan(plan) {
    if ((draft.length || queued.length || $("output-root").value) &&
        !window.confirm(t("Zastąpić bieżącą kolejkę i szkic? Zapisane plany pozostaną dostępne.",
          "Replace the current queue and draft? Saved plans will remain available."))) return;
    suggestionRequest++;
    draft.length = queued.length = 0;
    suggestedRoot = outputDirectory = "";
    $("output-root").value = "";
    showError("error", "");
    if (plan) {
      const copy = JSON.parse(JSON.stringify(plan));
      draft.push(...copy.draft);
      queued.push(...copy.queued);
      delete defaults.color;
      Object.assign(defaults, copy.defaults || {preset:catalog.baseline});
      currentProfile = "";
      applySettings(copy);
      $("output-root").value = copy.output;
      if (draft.length || queued.length) audioDirectory = directoryOf((draft[0] || queued[0]).audio);
    } else drawPlans("");
    showDestination();
    translate();
    if (!$("output-root").value) await suggestOutput(true);
    await changed(true);
  }
  $("load-plan").addEventListener("click", () => replacePlan(plans.get($("plans").value)));
  $("new-plan").addEventListener("click", () => replacePlan(null));
  function appearance(parent, job) {
    const label = add(parent, "label", "", "style-field");
    add(label, "span", t("Styl", "Style"), "caption");
    const style = add(label, "select");
    const option = (group, id) => {
      const item = add(group, "option", presetName(id));
      item.value = item.title = id;
    };
    option(style, catalog.baseline);
    const ribbons = ["ribbon-scaled", "ribbon-centered", "ribbon-aurora"];
    const family = add(style, "optgroup");
    family.label = t("Wstążki", "Ribbons");
    for (const id of ribbons) if (catalog.presets.includes(id)) option(family, id);
    const others = add(style, "optgroup");
    others.label = t("Pozostałe style · testowe", "Other styles · test");
    for (const id of catalog.presets) if (id !== catalog.baseline && !ribbons.includes(id)) option(others, id);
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
      modified();
    });
    const palette = add(field, "div", "", "palette");
    const chips = brand.map((color, i) => {
      const chip = action(palette, "", "EwP Brand® · " + color, () => {
        job.color = color;
        refresh();
        modified();
      });
      chip.className = "brand-" + i;
      return chip;
    });
    function modified() {
      changed();
    }
    function refresh() {
      const color = job.color ?? catalog.colors[job.preset];
      if (hex.test(color)) swatch.value = color;
      code.value = color;
      reset.disabled = job.color === undefined;
      chips.forEach((chip, i) => chip.setAttribute("aria-pressed", String(color.toUpperCase() === brand[i])));
    }
    style.addEventListener("change", () => {
      job.preset = style.title = style.value;
      refresh();
      modified();
    });
    swatch.addEventListener("input", () => {
      job.color = swatch.value.toUpperCase();
      refresh();
      modified();
    });
    code.addEventListener("input", () => {
      job.color = code.value.toUpperCase();
      if (hex.test(job.color)) swatch.value = job.color;
      reset.disabled = false;
      chips.forEach((chip, i) => chip.setAttribute("aria-pressed", String(job.color === brand[i])));
      modified();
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
      add(file, "small", "", "duplicate");
      appearance(row, job);
      const actions = add(row, "div", "", "actions");
      const move = offset => {
        draft.splice(i + offset, 0, draft.splice(i, 1)[0]);
        drawRows();
        changed();
        $("rows").children[i + offset].querySelector("select").focus();
      };
      action(actions, "↑", t("W górę", "Move up"), () => move(-1)).disabled = !i;
      action(actions, "↓", t("W dół", "Move down"), () => move(1)).disabled = i === draft.length - 1;
      action(actions, "×", t("Usuń z kolejki", "Remove from queue") + " · " + name, () => {
        draft.splice(i, 1);
        drawRows();
        changed();
      }).className = "danger";
    });
    controls();
    markDuplicates();
  }
  function appendFiles(paths) {
    if (!paths.length) return;
    audioDirectory = directoryOf(paths[0]);
    for (const audio of paths) draft.push({audio, ...defaults});
    drawRows();
    return changed();
  }
  $("clear").addEventListener("click", () => {
    if (draft.length > 1 && !window.confirm(t("Usunąć wszystkie pozycje z kolejki?", "Clear the entire queue?"))) return;
    draft.length = 0;
    drawRows();
    changed();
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
    changed();
  });
  $("suggest-output").addEventListener("click", () => suggestOutput(true));
  $("output-root").addEventListener("input", () => { showDestination(); changed(true); });
  $("reserve").addEventListener("input", () => changed(true));
  $("preview").addEventListener("change", () => { displayFormats(); return changed(true); });
  $("idle-percent").addEventListener("input", () => changed());

  function markDuplicates() {
    const seen = new Map(), repeated = new Set();
    const rows = [...queued, ...draft];
    rows.forEach((job, i) => {
      const path = catalog.native_picker ? job.audio.toLowerCase() : job.audio;
      const key = JSON.stringify([path, job.preset, colorOf(job).toUpperCase()]);
      if (seen.has(key)) { repeated.add(i); repeated.add(seen.get(key)); }
      else seen.set(key, i);
    });
    const warnings = [...$("accepted-rows").querySelectorAll("small"), ...$("rows").querySelectorAll("small")];
    warnings.forEach((node, i) => {
      node.hidden = !repeated.has(i);
      node.textContent = node.hidden ? "" : t("Duplikat", "Duplicate");
    });
    const skipped = rows.length - seen.size;
    $("duplicates").textContent = [
      skipped ? t("Powtórzenia zostaną pominięte. Liczba powtórzeń: ", "Repeated jobs will be skipped: ") + skipped : "",
      draft.length ? t("Dodaj nagrania do kolejki lub wyczyść szkic przed startem.", "Add or clear draft recordings before starting.") : "",
    ].filter(Boolean).join(" ");
  }
  function drawAccepted() {
    const table = $("accepted-rows");
    table.replaceChildren();
    $("queued-count").textContent = String(queued.length);
    queued.forEach((job, i) => {
      const row = add(table, "tr");
      add(row, "td", String(i + 1));
      const name = add(row, "td", fileName(job.audio));
      name.title = job.audio;
      add(name, "small", "", "duplicate");
      add(row, "td", presetName(job.preset));
      const cell = add(row, "td");
      const swatch = add(cell, "input");
      swatch.type = "color";
      swatch.value = colorOf(job);
      swatch.disabled = true;
      add(cell, "span", colorOf(job));
      action(add(row, "td"), "×", t("Usuń z kolejki", "Remove from queue") + " · " + fileName(job.audio), () => {
        queued.splice(i, 1);
        drawAccepted();
        changed(true);
      });
    });
    markDuplicates();
    controls();
  }
  $("enqueue").addEventListener("click", async () => {
    if (!draft.length || !$("render-form").reportValidity()) return;
    queued.push(...draft.splice(0));
    drawRows();
    drawAccepted();
    $("approved").scrollIntoView?.({block:"nearest"});
    await changed(true);
  });
  $("edit-all").addEventListener("click", () => {
    draft.unshift(...queued.splice(0));
    drawRows();
    drawAccepted();
    changed(true);
  });
  $("copy-queue").addEventListener("click", () => {
    if ($("settings").disabled) return;
    for (const {audio, preset, color} of state.jobs) {
      draft.push({audio, preset, ...(color ? {color} : {})});
    }
    switchTab("edit");
    drawRows();
    changed();
  });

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
        } else if (target !== "output") {
          const label = add($("entries"), "label");
          const item = add(label, "input");
          item.type = "checkbox";
          item.value = entry.path;
          choices.push(item);
          item.addEventListener("change", () => {
            if (target === "one" && item.checked) {
              for (const other of choices) if (other !== item) other.checked = false;
            }
            selectionCount();
          });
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
    $("selection").hidden = output;
    $("select-all-label").hidden = mode !== "many";
    $("browse-tip").textContent = output ? t("Wybierz folder nadrzędny i podaj nową nazwę.", "Choose a parent and enter a new name.")
      : t("Wybierz pliki poniżej.", "Choose files below.");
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
      await appendFiles(paths);
    } catch {
      await openBrowser(multiple ? "many" : "one");
    } finally { picking = false; controls(); }
  }
  $("add-files").addEventListener("click", () => pick(true));
  $("add-one").addEventListener("click", () => pick(false));
  // Browsers hide absolute paths. Only names, byte counts and timestamps leave
  // this event. Resolve the entire selection in one user-confirmed directory.
  const dropZone = $("drop-zone");
  window.addEventListener("dragover", event => {
    if (!event.dataTransfer?.types.includes("Files")) return;
    event.preventDefault();
    dropZone.dataset.over = String(dropZone.contains(event.target) && !$("settings").disabled);
  });
  window.addEventListener("dragleave", () => { dropZone.dataset.over = "false"; });
  window.addEventListener("drop", async event => {
    if (!event.dataTransfer?.types.includes("Files")) return;
    event.preventDefault();
    dropZone.dataset.over = "false";
    if (!dropZone.contains(event.target) || $("settings").disabled) return;
    const files = Array.from(event.dataTransfer.files, f => ({name:f.name, size:f.size, modified:f.lastModified}));
    if (!files.length || files.some(f => !/\.(wav|mp3)$/i.test(f.name))) {
      showError("error", t("Upuść pliki WAV lub MP3 z jednego folderu.", "Drop WAV or MP3 files from a single folder."));
      return;
    }
    picking = true;
    controls();
    showError("error", "");
    try {
      let folder = audioDirectory;
      const match = () => api("/api/drop-match", {directory:folder, files});
      let found = folder ? await match().catch(() => null) : null;
      let chosen = false;
      if (!found && catalog.native_picker) {
        const {paths} = await api("/api/pick-folder", {});
        if (!paths.length) return;
        folder = paths[0];
        found = await match();
        chosen = true;
      }
      if (!found) throw new Error();
      if (chosen || window.confirm(t("Potwierdź folder i liczbę nagrań", "Confirm folder and recording count") +
          "\n" + folder + "\n" + found.paths.length + " · " + files[0].name)) await appendFiles(found.paths);
    } catch {
      showError("error", t("Nie udało się potwierdzić ścieżek. Wybierz nagrania przez „Dodaj pliki”.",
        "Could not confirm paths. Use Add files to select the recordings."));
    } finally { picking = false; controls(); }
  });
  $("browse-files").addEventListener("click", () => openBrowser("many"));
  $("browse-output").addEventListener("click", async () => {
    if (!catalog.native_picker) return openBrowser("output");
    picking = true;
    controls();
    try {
      const {paths} = await api("/api/pick-folder", {});
      if (!paths.length) return;
      outputDirectory = paths[0];
      const name = fileName($("output-root").value) || "Waveform";
      $("output-root").value = outputDirectory.replace(/[/\\]$/, "") + "\\" + name;
      showDestination();
      await changed(true);
    } catch { await openBrowser("output"); }
    finally { picking = false; controls(); }
  });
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
    changed(true);
    $("browser").close();
    $("output-root").focus();
  });

  function addReveal(card, job, index, root) {
    if (!catalog.native_picker || job.state !== "SUCCEEDED" || !job.mov) return;
    const note = add(card, "small", "", "hint reveal-status");
    note.setAttribute("role", "status");
    const reveal = action(card, t("Pokaż w folderze", "Show in folder"),
      t("Pokaż w folderze", "Show in folder") + " · " + fileName(job.mov), async () => {
        reveal.disabled = true;
        note.textContent = t("Otwieram folder…", "Opening folder…");
        try {
          await api("/api/reveal", {index, output_root:root});
          note.textContent = "";
        } catch (error) { note.textContent = error.message; }
        finally { reveal.disabled = false; }
      });
  }
  async function forget(index) {
    if (state.busy || submitting || picking || !connected) return;
    const question = index === null ? t("Wyczyścić całą historię?", "Clear all history?")
      : t("Usunąć kolejkę z historii?", "Remove this queue from history?");
    if (!window.confirm(question + t(" Pliki pozostaną na dysku.", " Files will stay on disk."))) return;
    submitting = true;
    generation++;
    controls();
    try {
      await flush();
      const next = await api("/api/clear-results", {revision, index});
      revision = next.revision;
      history = next.history;
      drawHistory();
      render(next.state);
      if (!next.state.jobs.length) switchTab("edit");
    } catch (error) { showError("error", error.message); }
    finally { submitting = false; generation++; controls(); }
  }
  $("forget-last").addEventListener("click", () => forget(0));
  $("forget-all").addEventListener("click", () => forget(null));
  function drawHistory() {
    $("past").hidden = !history.length;
    $("history").replaceChildren();
    for (const [index, batch] of history.entries()) {
      const detail = add($("history"), "details");
      add(detail, "summary", fileName(batch.output_root) + " · " + batch.jobs.length);
      add(detail, "code", batch.output_root, "path");
      action(detail, t("Usuń z historii", "Remove from history"), fileName(batch.output_root), () => forget(index + 1));
      if (batch.error) add(detail, "p", batch.error, "error");
      batch.jobs.forEach((job, i) => {
        const card = add(detail, "article", "", "job");
        add(card, "strong", fileName(job.audio) + " · " + job.state);
        add(card, "p", presetName(job.preset) + " · " + colorOf(job), "hint");
        for (const path of [job.audio, job.mov, job.preview, job.result_json, job.log_path])
          if (path) add(card, "code", path, "path");
        if (job.error) add(card, "p", job.error, "error");
        addReveal(card, job, i, batch.output_root);
      });
    }
  }
  async function loadHistory() {
    try {
      history = await api("/api/history");
      drawHistory();
    } catch (error) { showError("error", error.message); }
  }
  function render(next) {
    const finished = state.busy && !next.busy;
    if (next.output_root && state.output_root !== next.output_root && !submitting) loadHistory();
    if (next.busy && !state.busy) switchTab("run");
    state = next;
    controls();
    $("results").dataset.busy = String(state.busy);
    if (finished) suggestOutput();
    showError("queue-error", state.error);
    const jobs = state.jobs;
    const count = key => jobs.filter(job => job.state === key).length;
    const active = jobs.findIndex(job => job.state === "RUNNING");
    const labels = {
      QUEUED: t("Oczekuje", "Queued"), RUNNING: t("Renderowanie", "Rendering"),
      SUCCEEDED: t("Gotowe", "Succeeded"), FAILED: t("Błąd", "Failed"),
      NOT_ATTEMPTED: t("Pominięte", "Not attempted"), INTERRUPTED: t("Przerwane", "Interrupted")
    };
    $("active").textContent = state.busy
      ? (active < 0 ? t("Przygotowanie kolejki", "Preparing queue")
        : labels.RUNNING + " " + (active + 1) + "/" + jobs.length + " · " + fileName(jobs[active].audio))
      : t("Wyniki ostatniej kolejki", "Last queue results");
    const completed = count("SUCCEEDED") + count("FAILED");
    const frames = jobs[active]?.percent;
    const percent = Math.min(state.busy ? 99 : 100, Math.floor((100 * completed + (frames ?? 0)) / (jobs.length || 1)));
    $("progress-box").hidden = !jobs.length || (!state.busy && count("SUCCEEDED") !== jobs.length);
    $("progress").value = percent;
    $("percent").textContent = t("Postęp kolejki ", "Queue progress ") + percent + "%" +
      (frames != null ? t(" · bieżący plik ", " · current file ") + frames + "%" : "");
    $("summary").textContent = ["SUCCEEDED", "FAILED", "NOT_ATTEMPTED", "INTERRUPTED"].filter(k => count(k))
      .map(k => labels[k] + " " + count(k)).join(" · ") +
      (state.duplicates?.length ? t(" · pominięte duplikaty ", " · skipped duplicates ") + state.duplicates.join(", ") : "");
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
      if (job.state === "SUCCEEDED") {
        add(card, "strong", [job.mov && "MOV", job.result_json && "JSON", job.preview && "MP4"].filter(Boolean).join(" + "));
        if (job.mov) add(card, "code", job.mov, "path");
        if (job.preview) add(card, "code", job.preview, "path");
      }
      addReveal(card, job, i, next.output_root);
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
    if (!queued.length || draft.length || !output_root.trim()) {
      showError("error", t("Dodaj nagrania i wybierz nowy folder wyników.", "Choose recordings and a fresh output folder."));
      return;
    }
    submitting = true;
    generation++;
    controls();
    showError("error", "");
    try {
      await flush();
      const accepted = await api("/api/start", {jobs: queued, output_root, revision});
      revision++;
      queued.length = 0;
      $("output-root").value = suggestedRoot = "";
      showDestination();
      saved = JSON.stringify(editor());
      drawRows();
      drawAccepted();
      switchTab("run");
      render(accepted);
      await loadHistory();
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
      drawAccepted();
      drawProfiles();
      drawPlans();
      drawHistory();
      lastJobs = "";
      render(state);
    }
  }
  $("lang").addEventListener("change", () => { translate(); changed(); });
  async function init() {
    if (!token) {
      showError("error", t("Otwórz pełny adres z terminala razem z #token.", "Open the full terminal URL including #token."));
      return;
    }
    try {
      catalog = await api("/api/presets");
      const ws = await api("/api/workspace");
      revision = ws.revision;
      persistent = ws.persistent;
      const previous = ws.editor;
      Object.assign(defaults, previous.defaults || {preset: catalog.baseline});
      draft.push(...previous.draft);
      queued.push(...previous.queued);
      for (const [name, profile] of Object.entries(previous.profiles)) profiles.set(name, profile);
      for (const [name, plan] of Object.entries(previous.plans || {})) plans.set(name, plan);
      $("lang").value = previous.lang;
      applySettings({reserve:10, preview:false, idle_percent:0, ...previous});
      $("output-root").value = previous.output || "";
      if (draft.length || queued.length) audioDirectory = directoryOf((draft[0] || queued[0]).audio);
      showDestination();
      state = await api("/api/state");
      if (!audioDirectory && state.jobs.length) audioDirectory = directoryOf(state.jobs[0].audio);
      let chosen;
      try { chosen = window.sessionStorage.getItem(viewKey); } catch { /* Optional. */ }
      switchTab(state.jobs.length && (chosen === "run" || (!chosen && (state.busy || (!draft.length && !queued.length)))) ? "run" : "edit");
      await loadHistory();
      translate();
      saved = JSON.stringify(editor());
      ready = true;
      if (!state.busy && !previous.output) await suggestOutput();
      await changed(true);
      poll();
    } catch (error) { showError("error", error.message); }
  }
  init();
})();
