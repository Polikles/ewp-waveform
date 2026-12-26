# Operator instructions

For current work start with the [PL/EN browser guide](../docs/26-local-gui.md),
the [active backlog](../docs/99-roadmap.md#active-queue-and-windows-backlog)
and the [internal Windows installer](../docs/28-windows-installer.md). An older
installation keeps its bundled GUI until it is explicitly updated.

The [Windows review list](windows-queue-review.md) covers recent queue
changes and both peak-shape comparisons in Polish and English.

The earlier checkout and CLI recipes below cover
`waveform` with uv, Python >=3.12,<3.13 and system FFmpeg. Ubuntu/WSL is a
reference recipe, not a blanket clean-host qualification. They are not the
architecture spec (`docs/`).

1. [`install.md`](./install.md) — checkout/uv recipe, restored-environment notes and qualification boundaries.
2. [`runbook.md`](./runbook.md) — daily CLI, outputs, SKIP/resume, limits, future host QA checklist (not a completed deployment test).

Version 0.3.0 adds opt-in [experiment tooling](../docs/24-experiments.md), preserving the opt-in mapping7 ribbon, separate Moving mouth,
selectable appearance/reflection/horizon and foreground modes. Existing CLI
defaults and transparent MOV/PNG outputs remain unchanged. See
[`../WORK_STATUS.md`](../WORK_STATUS.md) for bounded operator feedback and the
separate performance qualification. The browser now offers optional dark MP4
copies. Standalone CLI conversion and full manuals remain future work.

Developer quality gates remain in [`../DEVELOPMENT.md`](../DEVELOPMENT.md).

## Local workspace and project VM

| Where | Work |
| --- | --- |
| Local workspace | Product code, documentation and brandbook reconciliation, local automated tests, and native Windows or Resolve checks when required. |
| Hermes in the project VM | Independent review of an exact revision, Linux and VM-specific verification, and authorized experiments or evidence collection that require VM resources or retained artifacts. |

Write each Hermes prompt in English. Include the revision, the permitted scope,
acceptance checks and the evidence to return. Review reports should identify the
tested host and revision. Current engineering documentation is maintained in
English. Future project documentation, the security and privacy report, and user
instructions should be maintained as paired English and Polish editions.

The opt-in [WSL CPU/GPU suite](../docs/25-wsl-experiment-suite.md) is obtained
from a pinned normal checkout. GPU adapters are executable experiment tooling,
not production defaults or a claim of target runtime/Studio qualification.
