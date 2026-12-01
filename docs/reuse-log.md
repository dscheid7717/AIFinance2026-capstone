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

Check after the copy: `corporate` 27 tests OK, `investment` 27 tests OK, and `corporate/comps.py` runs.
