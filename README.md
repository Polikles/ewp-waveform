# EWP Waveform

> `ewp-waveform` generates deterministic transparent waveform assets locally through a browser interface and the `waveform` CLI.

## Status

- Specification baseline: accepted.
- Implementation status: FFmpeg MVP roadmap complete (code + operator runbook). Internal beta; visual QA of speech and long jobs are operator evidence, not missing commands.
- Development version: **0.8.0**; internal Windows per-user setup supports
  Quick update. The checkout GUI adds a persistent queue with per-file styles
  and colors. See the [active backlog](docs/99-roadmap.md#active-queue-and-windows-backlog)
  for verification boundaries. Opt-in approximation
  experiments remain operator-assessed; see
  [the experiment contract](docs/24-experiments.md).
- Release status: internal beta; no release candidate; no public release.
- Initial reference: Ubuntu/WSL2; native Windows development/testing/execution is also in scope.
  Select eventual deployment from measured end-to-end cost, compatibility and maintenance.
- Python baseline: Python 3.12.
- MVP reference renderer: FFmpeg.
- Planned MVP2 renderer: custom multi-pass renderer.
- License: EWP Waveform Community License 1.0 (source-available, not OSI Open Source).

## Scope

The project ends at the reusable asset boundary:

```text
audio input
    |
    v
ewp-waveform
    |
    v
transparent waveform assets
    |
    v
DaVinci Resolve / external compositor
```

Audio editing/mastering, transcription, subtitles, source separation, final scene composition, and publishing are outside scope.

## Install and run

### Local browser interface

With the existing prepared Python 3.12 environment and FFmpeg/ffprobe, run from
this checkout:

```bash
.venv/bin/python -m ewp_waveform.gui
```

Open the complete loopback URL printed in the terminal if the browser does not
open automatically. Use **Add files** to select multiple WAV/MP3 files or
**Add another** for one. Each entry starts with the approved Refined Ribbon
production preset and accepts its own style and waveform color. Choose a new
output directory. Click **Add to queue**, review the table and space estimate,
then click **Start queue**. Keep the service running until it finishes.
Each distinct job shows its state, logs and validated MOV/JSON paths
or error. No audio is uploaded. Use `--no-browser` for manual opening and
`--port 8766` if the default port is busy. See [GUI workflow and decisions](docs/26-local-gui.md).
For internal Windows installation see [the per-user setup](installer/README.md).
Native Windows acceptance, final branding and GPU work are separate.

### Saved refined-ribbon production helper

For the saved stationary refined-ribbon appearance (mapping7 / filled-ribbon-v2),
the recommended ordinary path is **CPU**, using the already prepared environment.
From the updated clean main checkout in native Windows PowerShell (preserve local
work if Git refuses the update):

```powershell
git pull --ff-only
py -3 scripts/render_refined_ribbon.py --audio "D:\test-waveform\s0e00\s0e00-Damian.wav"
```

No environment activation or new setup is needed when preparation is already
valid. Each invocation uses a fresh output directory and prints native MOV/result
paths. Import the transparent ProRes4444 MOV into Resolve Studio. Repeat `--audio`
to queue selected recordings sequentially, with one MOV and result JSON per input.
The queue accepts more than two entries; input-local failures do not block later
files, but supervision, resource or evidence/storage failures stop dispatch.
See the [two-file example and exit codes](Instructions/runbook.md#recommended-saved-refined-ribbon-production-path).
The accepted asset can remain in the edit; no render is required just to close
this optimization pass. See the [production usage details](EXPERIMENTS.md#ordinary-full-file-windows-cpu-render-no-experiment-campaign)
and [completed comparison / bounded CPU selection](docs/notes/refined-ribbon-cpu-selection-20261115.md).
CUDA remains opt-in; other styles and later multi-file throughput work are separate.

For the opt-in WSL/CUDA/native Windows CPU/Vulkan experiments, use the single
[canonical operator guide](EXPERIMENTS.md). From a clean checkout:

```bash
# WSL
python3 scripts/run_experiments.py --audio "/mnt/d/test-waveform/s0e00/s0e00-Damian.wav" --cuda --install-cuda
```

```powershell
# Native Windows
py -3 scripts/run_experiments.py --audio "D:\test-waveform\s0e00\s0e00-Damian.wav" --prepare-ffmpeg
```

The driver inventories the original environment, selects/prepares the locked
project environment, verifies input and clean source, runs baselines and matched
experiments, validates outputs, generates views and prints the final report path.
No manual exports, source-pin reconstruction or multi-script startup is required.

Operator path (Ubuntu 24.04 / WSL2): [`Instructions/install.md`](./Instructions/install.md) then [`Instructions/runbook.md`](./Instructions/runbook.md).

```bash
uv sync --no-dev
uv run waveform doctor
uv run waveform preview "/path/to/file.wav" --duration 8 --output-dir "/path/to/out"
uv run waveform render "/path/to/audio" --preset iuris-default --output-dir "/path/to/out"
```

`INPUT` may be one file or one directory. Recursion is opt-in. Full CLI: `docs/05-cli-specification.md`.

## Core rules

- Source audio is immutable.
- One source track normally maps to one waveform asset.
- FFmpeg is a backend, not the public configuration model.
- CLI and browser GUI use the same application API.
- Visual presets are separate from performance profiles.
- Alpha transparency is mandatory.
- ProRes 4444 and PNG sequence are MVP formats.
- FPS is part of render identity; output format and performance settings are not. Default **60**; 30 is supported.
- Chunking and resume must preserve temporal/visual continuity. `jobs` is a process count for independent scroll chunks, not a look setting.
- Equivalent completed jobs are skipped by deterministic render signature.
- Canonical results are schema-valid JSON.
- Repository documentation is written in English.

See `docs/README.md` for the documentation index and normative precedence.

## License

`ewp-waveform` is source-available under the **EWP Waveform Community License 1.0**. It is not Open Source software in the OSI sense.

See [`LICENSE`](./LICENSE) and [`LICENSING.md`](./LICENSING.md).

For the opt-in runnable CPU/GPU experiment suite, use
[EXPERIMENTS.md](EXPERIMENTS.md); [chapter 25](docs/25-wsl-experiment-suite.md)
documents technical measurement and validation contracts only.
Its adapters do not select GPU in production or establish target/Studio acceptance.
