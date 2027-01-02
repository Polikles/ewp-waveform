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

The loopback address limits network reach. The port alone identifies a service,
not the client. A fresh random fragment lets the opened page authenticate its
API calls with the X-Waveform-Token header. This complements host, origin and
fetch checks for file browsing, Explorer and writes. The initial HTTP request
omits the fragment. Treat browser history and the printed URL as private. This
does not isolate a compromised Windows account. I recommend automatic opening.

### Sesje lokalne · Local sessions

Dwie karty jednego serwera korzystają z tej samej kolejki. Po ponownym
uruchomieniu serwera użyj nowego adresu z tokenem. Do równoległych testów
z kodu źródłowego każdemu procesowi przypisz inny port, osobny katalog
danych i osobne miejsce na wyniki. Jeśli kolejka jest już otwarta, drugi
serwer kończy pracę przed odczytem jej stanu, również na innym porcie.
Wróć do adresu pierwszego serwera lub poczekaj na jego zamknięcie.
Zamknięcie karty pozostawia serwer uruchomiony. Po awarii system zwalnia
blokadę samoczynnie. Pozostaw pusty plik `state/Waveform queue.lock` na dysku.
Przed aktualizacją zamknij wszystkie starsze wersje. Blokada wymaga, żeby
oba procesy korzystały z nowej wersji na tym samym lokalnym systemie.
Do równoczesnych testów Windows i WSL użyj oddzielnych katalogów danych.

Two tabs of one server share the queue. Open the fresh URL after a restart.
For independent checkout tests give each process a different port, its own
data root and a separate output destination. A second launch against the
same queue exits before reading its state, even on a different port.
Return to the first URL or wait for that server to exit. Closing the tab
leaves the server running. The OS releases ownership after a crash. Leave
the empty `state/Waveform queue.lock` file in place. Installed launch
protections still apply.

Use the updated program for all instances. Stop any older version before
switching. This protection coordinates cooperating processes on the same
local OS and filesystem. It does not cover simultaneous access from Windows
and WSL to a shared mount, network shares or programs that ignore the lock.
Independent queues share CPU and free space.

### Plany, profile i historia · Plans, profiles and history

**Zapisz jako…** zapisuje pod nazwą kopię szkicu, tabeli, folderu i ustawień.
**Wczytaj** przywraca kopię do edycji. Jeśli folder już istnieje, wybierz nowy.
**Nowa kolejka** czyści szkic, tabelę i wybór folderu. **Usuń plan** zapomina
tylko zapisany plan. Wybierz profil, zmień ustawienia i zapisz pod tą samą nazwą
albo nową. Wpisz nazwę w oknie programu i wybierz **Zapisz**. Zastąpienie
istniejącej pozycji wymaga potwierdzenia. Profil obejmuje styl, kolor, rezerwę,
ruch w ciszy i opcję MP4.
W wynikach usuń wybraną kolejkę z historii lub wyczyść wszystkie wpisy,
również przerwane i błędne. Pliki, plany i profile pozostają na dysku.

**Save as…** captures an independent copy of the draft, table, destination
and settings. **Load** restores a plan for editing. Choose a new destination
if the original already exists. **New queue** clears the working selections
and resets the destination. **Delete plan** forgets only the saved plan.
Select, edit and save a profile under the same or a new name. Enter the name
in the app and choose **Save**. Replacing an entry requires confirmation. Profiles store
style, color, reserve, quiet motion and MP4. Older profiles change style and
color only. Results allow removal of one batch or the whole history, including
failed and interrupted runs. This preserves files, plans and profiles.
No restore schedules work. Active renders lock editing and history removal.

### Operator steps · English

1. Select **Add files** for one or more local WAV/MP3 recordings, or **Add another**
   for a single recording. On Windows use Ctrl or Shift in the system dialog.
   **Browse folders** offers checkboxes and **Select all recordings** on every host.
   You can also drop files from one folder. Confirm the directory when asked.
2. The approved baseline is **Refined Ribbon** (`iuris-ribbon-refined-production`,
   saved CPU `ribbon-lut`, preset color `#C7E6EC`). Choose **Ribbons → Ribbon
   Aurora** for a luminous contour and seven moving strands. The color in
   each row sets the hue of its own gradient, highlights and reflection.
   New rows inherit the current defaults. **Apply style and color to all** replaces
   every queued selection. Each row also has its own style, color swatch, hex
   field and reset arrow. Reset restores the selected preset's color.
3. Use the six EwP Brand® swatches or any custom color. Save named style and
   color profiles in the defaults panel. A quiet-motion setting of zero keeps
   the preset. The optional 1–15% visual floor applies to the baseline, scaled,
   centered and Aurora ribbons. Select **Refined Ribbon · scaled** or **Ribbon Centered**
   to try [linear height matching](11-normalization.md#reference-ribbons).
4. Order the draft with the arrows and choose **Add to queue**. Check the
   table. Identical path, style and effective color combinations render once.
   Add further groups or move the table back to the draft to edit it.
5. Select a new destination. The Windows folder picker can create a parent.
   Waveform creates a fresh child for this run. Check the estimate and adjust
   free space for editing (minimum 11 GB). Enable a silent, dark MP4 if needed.
6. Select **Start queue**. The second tab shows progress and the last results.
   Use **Show in folder** on Windows for a verified MOV. Many players mishandle
   alpha. I recommend Resolve Studio for editing and VLC for a quick look.
   MP4 is opaque. Look in the batch's `output` folder for all three files.
7. Wait for **Saved locally** before refreshing. After a server restart, open
   the newly printed URL. Copy the last batch to the draft for an explicit rerun.

### Obsługa · Polski

1. **Dodaj pliki** otwiera okno wyboru nagrań WAV lub MP3. W Windows użyj Ctrl
   lub Shift, aby wybrać kilka nagrań. **Dodaj kolejny** dopisuje jeden plik.
   W **Przeglądaj foldery** możesz zaznaczyć także wszystkie nagrania z folderu.
2. Domyślny **Refined Ribbon · wzorzec** to zatwierdzony styl z profilem
   `ribbon-lut`. Ustaw styl i kolor przed dodaniem plików lub zastosuj je do
   całej kolejki. W każdym wierszu możesz wybrać inny styl i kolor. Strzałka
   obok kodu koloru przywraca kolor zapisany w wybranym stylu.
   Wybierz **Wstążki → Ribbon Aurora**, żeby uzyskać świetlisty kontur i siedem
   ruchomych linii. Kolor w każdym wierszu wyznacza odcienie gradientu,
   poświaty i odbicia dla tego pliku.
3. Możesz upuścić pliki z jednego folderu na panel nagrań. Przeglądarka ukrywa
   ścieżki, więc potwierdź folder. Wybierz kolor z palety EwP Brand® lub własny.
   **Zapisz profil** zapamiętuje domyślny styl i kolor. Dla wzorca Refined Ribbon
   oraz wstążek skalowanej, środkowej i Aurory możesz ustawić ruch w ciszy od 1 do 15%.
   Zero zachowuje ustawienie stylu. Do prób z wyższymi szczytami wybierz
   **Refined Ribbon · skalowany** albo **Ribbon Centered · środek**.
4. Ułóż pliki strzałkami i kliknij **Dodaj do kolejki**. Sprawdź tabelę.
   Identyczne połączenie ścieżki, stylu i koloru jest renderowane tylko raz.
   Możesz dodać następną grupę lub wybrać **Edytuj kolejkę**.
5. **Wybierz folder** pozwala utworzyć folder nadrzędny w Windows. W jego
   obrębie program tworzy osobny folder wyników. Sprawdź szacunek i ustaw
   rezerwę na montaż (co najmniej 11 GB). Opcjonalnie zaznacz podgląd MP4.
6. **Start kolejki** otwiera drugą kartę z postępem. **Pokaż w folderze**
   wskazuje gotowy MOV w Eksploratorze. Wiele odtwarzaczy błędnie wyświetla
   przezroczystość. Do montażu polecam Resolve Studio, do podglądu VLC lub
   nieprzezroczysty, niemy MP4 na ciemnym tle. Wszystkie trzy pliki są
   w folderze `output` danej kolejki.
7. Zaczekaj na **Zapisano lokalnie** przed odświeżeniem. Po restarcie serwera
   otwórz nowy adres z terminala. Możesz skopiować ostatnią kolejkę do szkicu.

### EwP Brand · English / Polski

I include my EwP Brand palette as a reference for creating your own styles.
The colors can be used in rendered waves. I reserve the EwP identity, logos,
icons and original graphics, including the moving gear shared with EwP
Transcripts. I do not license them as open source or permit modification
or use in other projects. See [License §17.1](../LICENSE).

Paletę EwP Brand, której używam w EwP, dodaję jako punkt odniesienia do
tworzenia własnych stylów. Kolorów możesz używać w renderowanych falach.
Zastrzegam prawa do identyfikacji wizualnej EwP, logotypów, ikon i autorskich
grafik, w tym zębatki wspólnej z EwP Transcripts. Nie udostępniam ich na
licencji open source. Nie zezwalam na ich modyfikowanie ani używanie
w innych projektach. Szczegóły znajdziesz w [licencji w punkcie 17.1](../LICENSE).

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

The Windows folder dialog can create a parent. The browser fallback chooses
an existing parent and a new folder name. Existing run roots and
roots inside Git are refused. No files are uploaded to the browser or a remote
service, mixed, edited or modified. Inputs may share names or refer to the same
source with different presets. Input durations need not match.

Nonempty path text is passed unchanged to host validation, not trimmed. Spaces
inside paths and leading/trailing whitespace in filesystem components are
preserved wherever the host supports them, including new output folder names.
Whitespace-only fields are empty. Whitespace before an absolute root is not
silently repaired into a different path; existing absolute-path validation applies.

The queue shows QUEUED, RUNNING, SUCCEEDED, FAILED, INTERRUPTED and NOT_ATTEMPTED states. A
success displays its validated transparent ProRes 4444 MOV and schema-valid result
JSON paths as selectable text. Open these paths in the local filesystem/NLE;
the service intentionally has no arbitrary-file download endpoint. A failed
entry displays a short actionable error and the relevant local log path when
available, not the child-process traceback. Full child stdout/stderr and the
production failure details remain in the retained per-entry logs.
Browser submissions with a saved revision publish to one `output` per batch,
including one-item runs. Each file starts with the dispatch number, then
the source stem, preset and render identity. MOV and MP4 share a stem and
the result adds `_results.json`. The JSON references the final MOV path.
Numbered `tracks` and `logs` hold the isolated workdirs and diagnostics.
Child command records describe staging. The final per-job `publication.json`
identifies the delivered files. Exclusive hard links on the same volume
avoid copying media. Staging media names are released after readback.
Use a local volume with hard-link support such as NTFS. Prior outputs and
the CLI and unversioned API layouts stay unchanged.

### Local state, space and preview

- The browser saves editor settings, named color/style choices, drafts, the
  accepted table, latest queue and earlier batches to `state/Waveform queue.json`
  in the selected data root (standalone default under `~/.ewp-waveform`).
  This private file contains local paths and diagnostics. Keep it out of Git.
  Recovery writes use a same-directory replacement. Malformed files are
  preserved. Each persistent application controller acquires a non-blocking
  OS lock before recovery and holds it across JSON replacements. An unavailable
  lock prevents startup. Embedders must call `close_admission()` and `wait()`
  on shutdown. The controller anchors a relative state directory to its
  initial working directory. Active work retains ownership through the final
  save. In-memory controllers have no shared checkpoint. Stale tab revisions
  are rejected. No media or authentication token is serialized.
  Authenticated `GET /api/history` reads previous batches on demand.
  `POST /api/clear-results` takes a revision and an index. Zero removes the
  latest batch, positive indices count back through history and JSON null
  clears all batches. Removing the latest batch promotes its predecessor.
  The response contains the new revision, state and history. No filesystem
  target can be supplied. Only the local checkpoint is rewritten. A new
  run archives its predecessor. Earlier versions' overwritten snapshots
  cannot be recovered automatically. The browser remembers the current
  tab during refresh. It retains only the tab name in session storage.
  The loopback port can stay fixed. A fresh URL fragment authorizes each
  new server process. Keep that value private and out of shared terminal logs.
- Authenticated GET/POST `/api/workspace` reads or saves editor data. A browser
  start includes its revision and the matching accepted table. Repeated effective
  jobs keep their first position. The result lists skipped one-based indices.
  CLI semantics are unchanged. `/api/drop-match` checks name, size and timestamp
  under a selected folder. These are selection hints, not proof of identity.
  Confirm the actual path before accepting. If metadata differs, use Add files.
  `/api/pick-folder` takes an empty JSON object. Disconnects release the dialog.
  `/api/reveal` takes a zero-based result index and a recorded batch root.
  It can only select a successful MOV in that job's own output tree.
- The UI displays decimal GB. The internal reserve remains in GiB. I round
  saved reserves up to the nearest whole GB so the protected space never falls.
  `/api/storage` estimates WAV costs from the existing spike rate scaled by
  canvas and fps. The browser repeats admission at start. The model sums
  unique estimated outputs, adds the largest temporary copy plus 1 GiB and
  the chosen reserve. MP4 adds a planning allowance of 25%. A known-duration
  job gets a growth ceiling of at least 8 GiB or twice its estimated output
  plus 1 GiB rounded up. MP3 and unreadable or unsupported WAV headers retain
  the 8 GiB fallback. These are estimates. Runtime monitoring still fences
  dispatch on storage failure. There is no automatic file deletion.
- Queue progress weights jobs equally. Serial spectrum and temporal renders
  report actual frames every 300 frames plus first and last, capped at 99%
  until verification. Unsupported phases have no interpolated percentage.
  Failed batches show terminal counts. Timing history and ETA remain deferred.
- Optional MP4 copies are silent H.264 on #081018, encoded from verified
  transparent MOVs, probed for stream format, frames, dimensions and duration,
  then published alongside each master. They require libx264
  and filesystem hard links. The canonical result still describes the MOV.

## Technical decisions

- The browser is an adapter. Standard-library HTTP and static HTML/CSS/JavaScript
  avoid an additional web framework, desktop runtime, bundler or dependency set.
  The application controller owns selection validation, one-active-queue state
  and a background worker; renderer logic remains in the existing application.
- Both adapters dispatch typed entries through the same sequential CPU queue.
  GUI baseline entries retain the saved ProRes 4444 / ribbon-lut recipe even
  within a mixed queue. The two opt-in reference ribbons also use the serial
  CPU LUT path. Aurora renders a native-resolution, per-pixel gradient in
  straight RGBA on CPU. It uses the serial non-LUT default and ProRes 4444.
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
  preset controls and output contract. The original gear is shared with
  Transcripts. The transcription engine and Windows shell are separate.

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
cancel button, destructive cleanup, automatic retry or persisted queue scheduler.
A fresh server issues a new token, restores the last saved queue and marks
previously active work interrupted. No jobs are restarted automatically.
Existing CLI recovery semantics are unchanged.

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
