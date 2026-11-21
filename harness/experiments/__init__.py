# Loads every experiment module in this folder automatically, so adding an experiment is just adding a file with PROBE and score().

import importlib
import pkgutil

SCORERS = {}
for _m in pkgutil.iter_modules(__path__):
    _mod = importlib.import_module(f"{__name__}.{_m.name}")
    SCORERS[_mod.PROBE] = _mod.score
