# Integrated Financial Analysis System — FIN 43900 Capstone

> **AI use:** _(to write: which AI you used, for what, and that the analysis and decision are yours.)_
> **Education, not investment advice.** This is coursework for FIN 43900, AI in Finance, Purdue, Fall 2026.

**Author:** Drew Scheiderer · **Status:** setup. The two components are copied in and their tests pass;
the integration, the GenAI Studio component and the combined app are not built yet.

## What is here

| Folder | Component | Reused from |
|---|---|---|
| `corporate/` | NVIDIA valuation: pro-forma, DCF, beta, comps, sensitivity | Project 1, `SPCX-research/nvidia/` |
| `investment/` | Foundation reserve: mandate check, constrained search, stress runs, CPI signal | Project 2, `project2-portfolio/` |
| `docs/` | memo, validation and AI use, launch post, reuse log | new |

What was copied, from which commit, and every change made to reused code is in
[`docs/reuse-log.md`](docs/reuse-log.md).

## Run the tests

From this folder, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
cd corporate; ..\.venv\Scripts\python -m unittest test_project -v; cd ..
cd investment; ..\.venv\Scripts\python -m unittest test_project -v; cd ..
```

## Secrets

Copy `.env.example` to `.env` and fill in the values locally. `.env` is git-ignored and is never committed.
