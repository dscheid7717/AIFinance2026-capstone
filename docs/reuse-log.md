# Reuse Log — what the capstone took from Projects 1 and 2

The capstone spec (base requirement 2) asks you to reuse and repair Project 1 and Project 2 work, and to
disclose what you reused. This log records every copied file and every change to it.

## Copied on 2026-12-01

Committed versions only: working-tree changes in the source repos were not copied.

| Capstone path | Source | Source commit |
|---|---|---|
| `corporate/*.py`, `corporate/data/`, `corporate/output/`, `corporate/visible_output.json` | `SPCX-research/nvidia/` (Project 1) | `b4039e0` |
| `corporate/training/proforma.py` | `SPCX-research/proforma.py` (Lab 09 training engine, used by a known-answer test) | `b4039e0` |
| `corporate/training/comps.py` | `SPCX-research/asbury/comps.py` (Asbury training engine, used by `corporate/comps.py`) | `b4039e0` |
| `investment/*.py`, `investment/data/`, `investment/output/` | `project2-portfolio/` (Project 2) | `a76d648` |
| `.streamlit/config.toml` | `project2-portfolio/.streamlit/config.toml` | `a76d648` |

Not copied: the Project 1 and Project 2 docs, lab write-ups, transcripts and manifests. Those stay with their
own submissions. Both source repos are left unchanged; Project 2 is frozen through its appeal window.

## Changes to reused code

| Date | File | Change | Why |
|---|---|---|---|
| 2026-12-01 | `corporate/test_project.py` | `ROOT` now points to `corporate/training/` instead of the repo root | the Lab 09 training engine moved there |
| 2026-12-01 | `corporate/comps.py` | import path now points to `corporate/training/` instead of `../asbury` | the Asbury comps engine moved there |
| 2026-12-01 | `investment/analysis.py` | `parse_overrides` now reads `window_months` as an integer | `--set window_months=36` crashed: the value became 36.0, which cannot be a slice index. The Project 2 app was not affected (it passes an integer) |
| 2026-12-01 | `investment/app.py` | the status bar's CPI label takes its month from the data instead of the typed "(Sep)" | the label would have gone stale with new data |
| 2026-12-01 | `investment/app.py`, `corporate/app.py` | `import analysis` replaced by `from components import ...` | both components name their engine `analysis.py`; the combined app needs both at once |
| 2026-12-01 | `corporate/app.py` | AI-use statement added to the caption; "nvidia/" paths corrected to "corporate/" | capstone requirement 7; the folder was renamed in the copy |
| 2026-12-01 | `corporate/app.py`, `investment/app.py` | restyled onto the shared design system in `ui.py`: masthead with both statements, verdict banner, tear-sheet strip, ruled tables with status pills, re-themed charts; Project 2's own CSS block and the Project 1 pandas Styler removed. Engine calls, inputs and every number unchanged | one consistent, more readable interface across the capstone's three pages |

Check after the copy: `corporate` 27 tests OK, `investment` 27 tests OK, and `corporate/comps.py` runs.
Check after the changes above: `corporate` 27 OK, `investment` 27 OK, `test_integration` + `test_genai`
58 OK, and the integrated result leaves each component's frozen numbers unchanged (tested in
`test_integration.Link.test_integration_leaves_each_component_result_unchanged`).

Not changed: Project 2's `investment/output/changed-input-run.txt` is its Locked Changed-Input Record run
(volatility cap 11%), kept as the record it is.
