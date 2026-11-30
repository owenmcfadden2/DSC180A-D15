"""
Clean every table pulled from CBB Analytics and build the data folder the code reads.

Step 3 of the data pipeline. Run make_clean_tables.py first, then:
  python data_pipeline/make_share_package.py

Builds data/cbb_api/upload/ (gitignored; set CBB_RAW_DIR to change the base folder) with:
  - small tables as .csv (open in Google Sheets or Excel)
  - large tables as .csv.gz (pandas reads them directly: pd.read_csv("file.csv.gz"))
  - data_dictionary.csv covering every column in every file
  - README.md explaining each file

No API requests. The raw pulls are never modified.
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd

from make_clean_tables import (BASE, SYSTEM_FIELDS, auto_name, is_pct_field, section_of,
                               season_label)

RAW = BASE / "raw"
CLEAN = BASE / "clean"
SHARE = BASE / "upload"
GZIP_OVER_MB = 50          # tables bigger than this as plain CSV get compressed
SHEETS_CELL_LIMIT = 10_000_000

# Readable names for ID and context fields shared across tables
NAMES = {
  "playerId": "Player ID", "teamId": "Team ID", "gameId": "Game ID", "competitionId": "Competition ID",
  "conferenceId": "Conference ID", "divisionId": "Division ID", "fullName": "Player",
  "teamMarket": "Team", "teamName": "Team Name", "teamMarketAgst": "Opponent",
  "teamIdAgst": "Opponent Team ID", "conferenceIdAgst": "Opponent Conference ID",
  "homeMarket": "Home Team", "awayMarket": "Away Team", "homeId": "Home Team ID", "awayId": "Away Team ID",
  "homeScore": "Home Score", "awayScore": "Away Score", "gameDate": "Game Date",
  "isHome": "Home Game", "isWin": "Win", "isNeutral": "Neutral Site", "isPostSeason": "Postseason",
  "isMM": "March Madness", "isCT": "Conf Tournament", "inConferenceReg": "Conf Regular Season Game",
  "netRankAgst": "Opponent NET Rank", "quadAgst": "Opponent Quad", "position": "Pos",
  "classYr": "Class", "isOffense": "Side",
}

# Columns to show first in each table, if present (raw names)
LEAD = ["season_label", "gameDate", "gameId", "playerId", "fullName", "teamId", "teamMarket",
        "teamMarketAgst", "homeMarket", "awayMarket", "homeScore", "awayScore", "isOffense"]

conf_names = {}


def load(name):
  files = sorted((RAW / name).glob("*.csv"))
  if not files:
    return None
  return pd.concat((pd.read_csv(f, low_memory=False) for f in files), ignore_index=True)


def clean_generic(df, table, dictionary):
  """Readable names, percentages 0-100, season labels, lead columns first."""
  df = df.drop(columns=[c for c in df.columns if c in SYSTEM_FIELDS], errors="ignore")
  if "competitionId" in df.columns:
    seasons = load_seasons()
    df.insert(0, "season_label", df["competitionId"].map(seasons).map(
      lambda s: season_label(s) if pd.notna(s) else np.nan))
  if "isOffense" in df.columns:
    df["isOffense"] = df["isOffense"].astype(str).str.lower().map(
      {"true": "Offense", "1": "Offense", "false": "Defense", "0": "Defense"})
  if "conferenceId" in df.columns and conf_names:
    df.insert(df.columns.get_loc("conferenceId") + 1, "conf_name", df["conferenceId"].map(conf_names))

  order = [c for c in LEAD if c in df.columns] + [c for c in df.columns if c not in LEAD]
  df = df[order]

  out, used = {}, set()
  for raw in df.columns:
    if raw == "season_label":
      name = "Season"
    elif raw == "conf_name":
      name = "Conference"
    else:
      name = NAMES.get(raw) or auto_name(raw)
    if name in used:
      name = f"{name} [{raw}]"
    used.add(name)
    v = df[raw]
    if pd.api.types.is_numeric_dtype(v) and v.dtype != bool:
      if is_pct_field(raw) and v.abs().max() <= 1.5:
        v = (v * 100).round(1)
      elif pd.api.types.is_float_dtype(v):
        v = v.round(3)
    out[name] = v
    dictionary.append(dict(table=table, section=section_of(raw), column=name,
                           definition="", source_field=raw))
  return pd.DataFrame(out)


_seasons = None


def load_seasons():
  global _seasons
  if _seasons is None:
    c = pd.read_csv(RAW / "competitions" / "all.csv")
    _seasons = dict(zip(c["competitionId"], c["season"]))
  return _seasons


def write(df, name, readme):
  """Plain CSV if small, gzip if large. Returns the file name used."""
  SHARE.mkdir(parents=True, exist_ok=True)
  tmp = SHARE / f"{name}.csv"
  df.to_csv(tmp, index=False)
  mb = tmp.stat().st_size / 1e6
  cells = df.shape[0] * df.shape[1]
  if mb > GZIP_OVER_MB:
    gz = SHARE / f"{name}.csv.gz"
    df.to_csv(gz, index=False, compression="gzip")
    tmp.unlink()
    fname, size = gz.name, gz.stat().st_size / 1e6
  else:
    fname, size = tmp.name, mb
  sheets = "yes" if (fname.endswith(".csv") and cells < SHEETS_CELL_LIMIT) else "no (use Python)"
  readme.append((fname, df.shape[0], df.shape[1], round(size, 1), sheets))
  print(f"  {fname:42s} {df.shape[0]:>9,} rows {df.shape[1]:>5} cols {size:>8.1f} MB")
  return fname


def main():
  global conf_names
  SHARE.mkdir(parents=True, exist_ok=True)
  # Replace only files this script makes; never delete folders or anything else
  for f in list(SHARE.glob("*.csv")) + list(SHARE.glob("*.csv.gz")) + [SHARE / "README.md"]:
    try:
      if f.is_file():
        f.unlink()
    except PermissionError:
      raise SystemExit(f"Can't replace {f}: close it in Excel/Sheets/File Explorer and rerun.")
  conf = pd.read_csv(RAW / "conferences" / "all.csv")
  conf_names = dict(zip(conf["conferenceId"], conf["conferenceShortName"]))

  dictionary, readme = [], []
  print(f"Building {SHARE} ...\n")

  # 1. Already-clean tables from make_clean_tables.py and the model
  existing = ["players", "teams", "conferences", "transfers", "players_full", "teams_full"]
  for name in existing:
    f = CLEAN / f"{name}.csv"
    if f.exists():
      write(pd.read_csv(f, low_memory=False), name, readme)
    else:
      print(f"  (missing {f}; run make_clean_tables.py first)")
  dd_old = CLEAN / "data_dictionary.csv"
  if dd_old.exists():
    dictionary.extend(pd.read_csv(dd_old).to_dict("records"))

  # 2. New tables, cleaned from raw
  new_tables = [
    ("games", "games", None),
    ("team_game_box", "team_games", lambda d: d[d["isOffense"].astype(str).str.lower().isin(["true", "1"])]),
    ("player_game_box", "player_games", None),
    ("lineups_agg", "lineups", None),
    ("team_qualifier", "team_possession_types", None),
    ("player_agg_box_conf", "players_conference_only", None),
    ("team_agg_box_conf", "teams_conference_only", None),
    ("team_agg_pbp_conf", "teams_pbp_conference_only", None),
    ("player_agg_pbp_conf_incomplete", "players_pbp_conference_only_2025_26_INCOMPLETE", None),
  ]
  for raw_name, out_name, prep in new_tables:
    df = load(raw_name)
    if df is None:
      print(f"  (no data for {raw_name}; skipped)")
      continue
    if prep:
      df = prep(df)
    write(clean_generic(df, f"{out_name}.csv", dictionary), out_name, readme)
    del df

  # 3. Data dictionary, deduplicated
  dd = pd.DataFrame(dictionary)
  for col in ("section", "definition", "source_field"):
    if col not in dd:
      dd[col] = ""
  dd = dd.drop_duplicates(["table", "column"])[["table", "section", "column", "definition", "source_field"]]
  dd.to_csv(SHARE / "data_dictionary.csv", index=False)

  # 4. README
  desc = {
    "players": "One row per D1 player-season (2018-19 to 2025-26), curated readable columns",
    "teams": "One row per D1 team-season, curated readable columns",
    "conferences": "Conference strength, rank, and tier per season",
    "transfers": "Every transfer (200+ min before), before/after/change for 8 key stats",
    "players_full": "Every player-season column (881). Too big for Sheets",
    "teams_full": "Every team-season column (1,187)",
    "games": "One row per game: date, venue, score, NET rank, Quad, AP poll, postseason flags",
    "team_games": "One row per team per game (offense view): full box score, efficiency, game flow",
    "player_games": "One row per player per game, 2023-24 to 2025-26",
    "lineups": "Every 5-man lineup's season minutes and ratings, 2023-24 to 2025-26",
    "team_possession_types": "Team offense and defense by possession start type and length (long format)",
    "players_conference_only": "Player season box stats, conference regular-season games only",
    "teams_conference_only": "Team season box stats, conference regular-season games only",
    "teams_pbp_conference_only": "Team season play-by-play stats, conference games only",
    "players_pbp_conference_only_2025_26_INCOMPLETE": "2025-26 only, about 97% of players (API failed on the rest)",
  }
  lines = [
    "# CBB Analytics data (D1 men's basketball)",
    "",
    "Source: CBB Analytics REST API, pulled October 2026. D1 men's, 2018-19 through 2025-26.",
    "Licensed data: do not post publicly or commit to GitHub.",
    "",
    "## Reading the files",
    "- `.csv` files open in Google Sheets or Excel.",
    "- `.csv.gz` files are compressed CSVs. In Python: `pd.read_csv(\"player_games.csv.gz\")`.",
    "- Percentages are 0-100. Seasons look like `2025-26`.",
    "- Join tables on `Player ID`, `Team ID`, `Game ID`, and `Season`.",
    "- `data_dictionary.csv` lists every column in every file, with the original API field name.",
    "",
    "## Files",
    "",
    "| File | Rows | Columns | MB | Opens in Sheets | Contents |",
    "|---|---|---|---|---|---|",
  ]
  for fname, r, c, mb, sheets in readme:
    key = fname.replace(".csv.gz", "").replace(".csv", "")
    lines.append(f"| `{fname}` | {r:,} | {c} | {mb} | {sheets} | {desc.get(key, '')} |")
  lines += ["", "| `data_dictionary.csv` | | | | yes | Every column, every file |"]
  (SHARE / "README.md").write_text("\n".join(lines), encoding="utf-8")

  total = sum(f.stat().st_size for f in SHARE.iterdir()) / 1e6
  print(f"\nDone. {SHARE} is {total:,.0f} MB across {len(list(SHARE.iterdir()))} files.")
  print("Set DATA_DIR in local_paths.py to this folder (see SETUP.md).")


if __name__ == "__main__":
  main()
