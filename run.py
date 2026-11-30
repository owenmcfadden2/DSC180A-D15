"""
Reproduce the Quarter 1 results: fit the 11-role player archetype model.

Runs pooled_archetypes/notebooks/01_player_archetypes_eda.ipynb from top to
bottom and writes the outputs to local_outputs/pooled_archetypes/ (gitignored):
  results/player_archetype_results.csv   role weights for every player-season
  01_player_archetypes_eda_executed.ipynb   the notebook with its outputs

Usage, from the repo root (after following README.md):
  python run.py
"""

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent
NOTEBOOK = ROOT / "pooled_archetypes" / "notebooks" / "01_player_archetypes_eda.ipynb"
OUT_DIR = ROOT / "local_outputs" / "pooled_archetypes"


def check_data():
  import paths
  missing = [name for name, path in paths.ALL_FILES.items() if not path.exists()]
  if missing:
    sys.exit(f"Missing data files: {missing}. Run `python paths.py` and check DATA_DIR.")


def main():
  check_data()
  print(f"Running {NOTEBOOK.relative_to(ROOT)} (a few minutes)...")
  nb = nbformat.read(NOTEBOOK, as_version=4)
  client = NotebookClient(
    nb, timeout=None, kernel_name="python3",
    resources={"metadata": {"path": str(NOTEBOOK.parent)}},
  )
  client.execute()
  OUT_DIR.mkdir(parents=True, exist_ok=True)
  executed = OUT_DIR / "01_player_archetypes_eda_executed.ipynb"
  nbformat.write(nb, executed)
  print("Done.")
  print(f"  Results:  {(OUT_DIR / 'results' / 'player_archetype_results.csv').relative_to(ROOT)}")
  print(f"  Notebook: {executed.relative_to(ROOT)}")


if __name__ == "__main__":
  main()
