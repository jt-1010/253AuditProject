"""One module per experiment. Each defines PROBE (the probe id) and score(result, ctx).

Modules are discovered automatically, so adding an experiment means adding one file here
plus its probes/<id>.toml and tests/test_<id>.py. Nothing else has to change.
"""

from __future__ import annotations

import importlib
import pkgutil

SCORERS = {}
for _m in pkgutil.iter_modules(__path__):
    _mod = importlib.import_module(f"{__name__}.{_m.name}")
    SCORERS[_mod.PROBE] = _mod.score
