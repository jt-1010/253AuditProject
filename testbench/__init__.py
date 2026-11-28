# Paths to the main project folders, shared by the rest of the testbench.

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
PROBES_DIR = ROOT / "probes"
FIXTURES_DIR = ROOT / "fixtures"
RESULTS_DIR = ROOT / "results"
