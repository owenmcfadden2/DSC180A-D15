"""Year-to-year stability of the 11-role weights (Q1 report, Section 3).

Pairs each player's consecutive seasons by Player ID and measures how much his
role mix changed. Prints summaries only, never individual player rows.

Run from the repo root after `python run.py`:
    python role_stability.py > stability_output.txt
"""

import numpy as np
import pandas as pd

import paths

ROOT = paths.REPO_ROOT
CANDIDATES = [
  ROOT / "local_outputs" / "pooled_archetypes" / "results" / "player_archetype_results.csv",
  ROOT / "pooled_archetypes" / "results" / "player_archetype_results.csv",
]
SEED = 180


def changed_share(a, b):
  """Share of the role mix that moved between two seasons (0 = identical, 100 = no overlap)."""
  return 0.5 * np.abs(a - b).sum(axis=1)


def summarize(label, a, b):
  moved = changed_share(a, b)
  same_top = (a.argmax(axis=1) == b.argmax(axis=1)).mean()
  corr = np.array([np.corrcoef(x, y)[0, 1] for x, y in zip(a, b)])
  print(f"{label:<34} n={len(a):>6,}  mix moved: median {np.median(moved):5.1f}%, "
        f"mean {moved.mean():5.1f}%  | same top role {same_top:6.1%}  | median r {np.nanmedian(corr):.2f}")


role_path = next(p for p in CANDIDATES if p.exists())
roles = pd.read_csv(role_path)
role_cols = list(roles.columns[5:16])
ids = paths.load(paths.PLAYERS_FULL, usecols=["Player ID", "Season", "Player", "Team"])
roles = roles.merge(ids, on=["Player", "Season", "Team"], how="inner")
roles = roles.drop_duplicates(["Player ID", "Season"])
print(f"role file: {role_path.relative_to(ROOT)}")
print(f"player-seasons with Player IDs: {len(roles):,}\n")

nxt = roles.copy()
nxt["Season"] = nxt["Season"].map(lambda s: f"{int(s[:4]) - 1}-{s[2:4]}")
pairs = roles.merge(nxt, on=["Player ID", "Season"], suffixes=("", "_next"))
pairs["stayed"] = pairs["Team"] == pairs["Team_next"]
a = pairs[role_cols].to_numpy()
b = pairs[[f"{c}_next" for c in role_cols]].to_numpy()
print(f"consecutive-season pairs: {len(pairs):,} "
      f"({pairs['stayed'].sum():,} same school, {(~pairs['stayed']).sum():,} transferred)\n")

summarize("All pairs", a, b)
summarize("Same school", a[pairs["stayed"]], b[pairs["stayed"]])
summarize("Transferred", a[~pairs["stayed"]], b[~pairs["stayed"]])

# Baseline: the same player-seasons paired with a random different player from the next season
rng = np.random.default_rng(SEED)
shuffled = b[rng.permutation(len(b))]
summarize("Random pairing (baseline)", a, shuffled)

# Tougher baseline: random player with the same listed position (G or F) in the next season
pos_a = pairs["Pos"].fillna("?").to_numpy()
pos_b = pairs["Pos_next"].fillna("?").to_numpy()
keep = np.zeros(len(pairs), dtype=bool)
matched = np.empty_like(b)
for pos in set(pos_a):
  rows = np.where(pos_a == pos)[0]
  pool = np.where(pos_b == pos)[0]
  if len(pool):
    matched[rows] = b[rng.choice(pool, len(rows))]
    keep[rows] = True
summarize("Random, same position (baseline)", a[keep], matched[keep])

print("\nTop role kept the next season, by first-season top role (same school only):")
same = pairs[pairs["stayed"]]
top_a = same[role_cols].to_numpy().argmax(axis=1)
top_b = same[[f"{c}_next" for c in role_cols]].to_numpy().argmax(axis=1)
table = pd.DataFrame({"role": np.array(role_cols)[top_a], "kept": top_a == top_b})
print(table.groupby("role")["kept"].agg(["size", "mean"]).rename(
  columns={"size": "n", "mean": "kept top role"}).sort_values("n", ascending=False).round(3).to_string())
