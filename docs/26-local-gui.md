# 26 — Local browser render workflow

## Scope and launch

The loopback GUI is available in the checkout and in the installed application.
For internal Windows setup and launch, see [the installer contract](28-windows-installer.md).
For checkout use, select an already prepared Python 3.12 environment and FFmpeg/ffprobe:

```bash
.venv/bin/python -m ewp_waveform.gui
```

Run from the checkout. Open the complete terminal URL, including its `#` session
token, if automatic browser opening is unavailable. `--no-browser` suppresses
opening; `--port 8766` selects another loopback port (default 8765). No dependency
installation or tool acquisition happens at launch or when a render starts.

### Operator steps · English

1. Select **Add files** for one or more local WAV/MP3 recordings, or **Add another**
   for a single recording. On Windows use Ctrl or Shift in the system dialog.
   **Browse folders** offers checkboxes and **All audio files** on every host.
2. The approved baseline is **Refined Ribbon** (`iuris-ribbon-refined-production`,
   saved CPU `ribbon-lut`, preset color `#C7E6EC`). Other styles are for testing.
   New rows inherit the current defaults. **Apply style and color to all** replaces
   every queued selection. Each row also has its own style, color swatch, hex
   field and reset arrow. Reset restores the selected preset's color.
3. Use up/down arrows to change processing order. Removing a row affects only
   the draft. Select a fresh output folder, then **Render queue**. Accepted jobs
   move to the results list. Unsubmitted edits are lost on page reload.

### Obsługa · Polski

1. **Dodaj pliki** otwiera okno wyboru nagrań WAV lub MP3. W Windows użyj Ctrl
   lub Shift, aby wybrać kilka nagrań. **Dodaj kolejny** dopisuje jeden plik.
   W **Przeglądaj foldery** możesz zaznaczyć także wszystkie nagrania z folderu.
2. Domyślny **Refined Ribbon · wzorzec** to zatwierdzony styl z profilem
   `ribbon-lut`. Ustaw styl i kolor przed dodaniem plików lub zastosuj je do
   całej kolejki. W każdym wierszu możesz wybrać inny styl i kolor. Strzałka
   obok kodu koloru przywraca kolor zapisany w wybranym stylu.
3. Ułóż pliki strzałkami, wybierz nowy folder i kliknij **Renderuj kolejkę**.
   Usunięcie pozycji z listy zachowuje źródło. Odświeżenie strony przed startem
   usuwa roboczą listę. Po starcie można wrócić do widoku wyników tym samym adresem.

### Queue contract

POST `/api/start` accepts a nonempty `jobs` array with `audio` (absolute path),
`preset` (built-in identifier) and optional `color` (`#RRGGBB`) on each row,
plus a fresh absolute `output_root`. The legacy `audio` array remains supported
for the saved baseline. There is no separate item count limit. JSON metadata
is bounded to 1 MiB per request. The authorized `POST /api/pick-audio` accepts
only `{"multiple": true}` or `{"multiple": false}` and returns a `paths` array.
Cancellation yields an empty array. Windows uses a local PowerShell WinForms
dialog. The fallback uses directory listings. Neither route reads audio into
the browser. Each file produces an independent asset even with a shared episode
prefix. Dual-peak display from aligned mono inputs or a stereo source is future
work. The current workflow does not identify or separate speakers.

The output picker chooses an existing parent
and a new folder name; it does not create that folder itself. Existing roots and
roots inside Git are refused. No files are uploaded to the browser or a remote
service, mixed, edited or modified. Inputs may share names or refer to the same
source with different presets. Input durations need not match.

Nonempty path text is passed unchanged to host validation, not trimmed. Spaces
inside paths and leading/trailing whitespace in filesystem components are
preserved wherever the host supports them, including new output folder names.
Whitespace-only fields are empty. Whitespace before an absolute root is not
silently repaired into a different path; existing absolute-path validation applies.

The queue shows QUEUED, RUNNING, SUCCEEDED, FAILED and NOT_ATTEMPTED states. A
success displays its validated transparent ProRes 4444 MOV and schema-valid result
JSON paths as selectable text. Open these paths in the local filesystem/NLE;
the service intentionally has no arbitrary-file download endpoint. A failed
entry displays a short actionable error and the relevant local log path when
available, not the child-process traceback. Full child stdout/stderr and the
production failure details remain in the retained per-entry logs.
Multi-entry output roots contain independent numbered trees `tracks/01/output`,
`tracks/02/output`, … and `logs/01`, `logs/02`, … . A one-entry production run
uses `output` and `logs` directly. Published siblings are never retried or rewritten.

## Technical decisions

- The browser is an adapter. Standard-library HTTP and static HTML/CSS/JavaScript
  avoid an additional web framework, desktop runtime, bundler or dependency set.
  The application controller owns selection validation, one-active-queue state
  and a background worker; renderer logic remains in the existing application.
- Both adapters dispatch typed entries through the same sequential CPU queue.
  GUI baseline entries retain the saved ProRes 4444 / ribbon-lut recipe even
  within a mixed queue. Other GUI entries use the serial non-LUT default.
  An explicit color uses the existing `--waveform-color` override on a private
  copy. Publication readback checks the requested color. Preset files, CLI
  `--audio` and explicit `--job` behavior are unchanged.
- Queue observation is additive and optional for the CLI. State is not inferred
  by parsing terminal prose. Success is shown only after production verification
  and final storage checks; publication paths come from its retained receipt.
- A recoverable input failure is entry-local and leaves its successful sibling
  intact. Unclassified helper failures, storage/evidence errors, admission or
  monitoring failures and unverifiable process shutdown retain the queue's
  existing global dispatch fence. NOT_ATTEMPTED is not reported as FAILED or
  SUCCEEDED. Unexpected controller/observation failures are conservative refusals.
- A worker thread keeps HTTP and UI polling responsive. The browser requests
  state every 0.5 seconds; there is no invented percent-complete estimate. One
  server accepts at most one active queue, including concurrent tabs.
  Form controls are disabled during the queue and after loss of service.
  The first successful state poll clears the separate connection-loss alert and
  restores controls according to the current queue state. Queue/job errors and
  form validation errors are separate and are not cleared by reconnection.
- Reference interaction is EwP Transcripts at
  `fb7b9a5e311ba5c47c9ed536f00aa3fa9374c899`: file-oriented selection, an active-job
  panel and explicit status/error presentation. Waveform has its own code,
  assets, preset controls and output contract; it does not reuse transcription
  functionality, product assets or the reference's Windows shell.

## Local service security and lifecycle

The server binds only to `127.0.0.1`; there is no public-host option and no CORS
permission. API calls require a cryptographically random session token carried
in a request header. The launch URL carries the token in a fragment, not a query
string; fragments are not sent as HTTP requests or referrers. Host/Origin checks
and JSON-only bounded mutation requests reject cross-origin requests and DNS
rebinding. Static routes are an exact allowlist, not a filesystem server.
Local directory listing is token-protected; no symlink entries are offered.
Filenames, paths and diagnostics are rendered as text, not HTML. The service
needs the same local filesystem authority as the operator: this is not a
multi-user authentication system or sandbox. Do not share the launch token.

Keep the terminal service alive until the queue is finished. Closing or reloading
the browser does not cancel jobs; reopen the same complete launch URL to inspect
the current queue. Stop the service only while idle. There is deliberately no
cancel button, destructive cleanup, automatic retry, persisted queue scheduler,
resume UI or retained cross-restart history in this first slice. A fresh server
has a fresh token and empty in-memory status, while existing output/log files
remain on disk. Existing CLI recovery semantics are not changed.

## Verification boundaries

Unit tests cover controller validation, busy admission, state transitions,
global fencing and HTTP authorization/host/origin/path rules. Real integration
coverage sends GUI API requests for short synthetic inputs and distinct existing
styles, checks responsive state requests, ordinary-render non-overlap, selected
preset provenance, immutable sources, transparent ProRes 4444 content and
schema-valid JSON. A bad-input variant preserves its successful sibling. The
normal saved `--audio` launcher and explicit pairs remain separately covered by
the existing real CLI integration tests. `make check` and `make test-integration`
remain required gates; browser-driven acceptance and screenshots are retained
outside Git with exact candidate identities and independent review.

The focused `tests/unit/test_local_gui_web.py` checks execute the shipped
JavaScript with controlled DOM/HTTP boundaries using Node.js when available
(otherwise explicitly skipped). They cover first-poll reconnection while idle
and busy, preserved job/validation errors, exact submitted/picked path text and
whitespace-only refusals. This harness is not a live-browser acceptance check.
The GUI integration test covers corrupt-first and corrupt-second synthetic WAVs,
valid sibling completion, retained traceback diagnostics, and real paths with
leading/trailing whitespace in directory components. Same-style tests cover three
inputs in explicit order, the shared LUT policy, and a corrupt middle entry with
successes on both sides. A queue-wide storage fault fences both remaining entries.

These short Linux CPU checks establish local workflow correctness, not full-media
throughput, new appearance/style acceptance, Windows shell/packaging acceptance,
GPU qualification or NLE import acceptance.
