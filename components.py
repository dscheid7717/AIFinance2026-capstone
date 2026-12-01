"""Load the two reused components side by side.

Both Project 1 (corporate/) and Project 2 (investment/) name their engine module `analysis.py`, so a
plain `import analysis` can only ever reach one of them. This file loads each under its own name:

    from components import corporate, investment, engine

    corporate   -> corporate/analysis.py   (NVDA valuation and decision rule)
    investment  -> investment/analysis.py  (foundation reserve: mandate, search, stress runs)
    engine      -> investment/engine.py    (the reserve's portfolio math)

Nothing in the components is changed by loading them this way.
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent


def _load(folder, module_name):
    if module_name in sys.modules:
        return sys.modules[module_name]
    folder_path = ROOT / folder
    # The component's own helpers (dcf.py, proforma.py, engine.py) are imported by plain name.
    if str(folder_path) not in sys.path:
        sys.path.insert(0, str(folder_path))
    spec = importlib.util.spec_from_file_location(module_name, folder_path / "analysis.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


corporate = _load("corporate", "corporate_analysis")
investment = _load("investment", "investment_analysis")
engine = investment.engine
