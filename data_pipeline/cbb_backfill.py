"""
CBB Analytics REST API backfill (v3)

Pulls entity tables and stats tables for the competitions (seasons) you choose
and saves everything as CSV, one file per table per competition. Re-running is
safe: files that already exist are skipped, so an interrupted run just resumes.

The CBB Analytics data is licensed, so it is not included in this repository.
To rebuild it you need your own API key from CBB Analytics
(https://cbbanalytics.com). Never paste the key into this file or commit it;
the script only reads it from the CBB_API_KEY environment variable.

Setup (one time):
  pip install requests pandas

  Windows (PowerShell or Anaconda Prompt), then close and reopen the terminal:
    setx CBB_API_KEY "paste_your_key_here"
  Mac/Linux:
    export CBB_API_KEY="paste_your_key_here"

Optional environment variables:
  CBB_RAW_DIR       where to save the pulled files (default: data/cbb_api/ in
                    the repo root, which is gitignored)
  CBB_API_QUOTA     total requests your key allows (default 2000)
  CBB_PRIOR_USED    requests already used before this script started tracking
                    them (default 0)

Usage (from the repo root):
  python data_pipeline/cbb_backfill.py discover
  python data_pipeline/cbb_backfill.py backfill --comps 41097 --tier 1
  python data_pipeline/cbb_backfill.py backfill --comps 41097 40000 39000 --tier 2
  python data_pipeline/cbb_backfill.py combine
  python data_pipeline/cbb_backfill.py status

Docs:       https://rest.cbbanalytics.com/api-docs/
Glossary:   https://cbbanalytics.com/resources/glossary
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

HOST = "https://rest.cbbanalytics.com"
VERSION = "v3"
BASE_URL = f"{HOST}/{VERSION}"
PAGE_LIMIT = 1000          # API max per page
POLITE_SLEEP = 0.25        # seconds between pages; raise if you hit 429s
MAX_RETRIES = 3            # network drops: retry with growing waits, then try a smaller page
MIN_PAGE_LIMIT = 100       # smallest page size to fall back to when a page keeps failing
START_PAGE_LIMIT = PAGE_LIMIT  # page size to start each table with (set by --page-limit)

# Request budget. Every HTTP call counts, including failed ones.
QUOTA = int(os.environ.get("CBB_API_QUOTA", 2000))      # total requests your key allows
PRIOR_USED = int(os.environ.get("CBB_PRIOR_USED", 0))   # requests used before tracking started
RESERVE = 25               # never spend the last few; keep them for probes and fixes

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CBB_RAW_DIR", REPO_ROOT / "data" / "cbb_api"))
RAW_DIR = DATA_DIR / "raw"
COMBINED_DIR = DATA_DIR / "combined"
MANIFEST = DATA_DIR / "manifest.csv"
PARTIAL_DIR = DATA_DIR / "partial"   # page-by-page checkpoints for tables in progress
USAGE = DATA_DIR / "usage.csv"

# Tables that do not depend on a competition. Pulled once.
GLOBAL_TABLES = [
  {"name": "competitions", "path": "competitions", "params": {}},
  {"name": "conferences", "path": "conferences", "params": {}},
  {"name": "teams", "path": "teams", "params": {}},
  {"name": "players", "path": "players", "params": {}},
]

# Per-competition tables, grouped by priority.
# Tier 1: small and high value (rosters + season aggregates). Pull for every season.
# Tier 2: game-level and lineup data. Larger, still very useful.
# Tier 3: play-by-play scale data. Large; pull only for seasons you really need.
COMP_TABLES = {
  1: [
    {"name": "competition_teams", "path": "competition-teams", "params": {"divisionIds": 1}},
    {"name": "competition_team_players", "path": "competition-team-players", "params": {"divisionIds": 1}},
    {"name": "player_agg_box", "path": "stats/player/agg-box", "params": {"splits": "season"}},
    {"name": "player_agg_pbp", "path": "stats/player/agg-pbp", "params": {"splits": "season"}},
    {"name": "team_agg_box", "path": "stats/team/agg-box", "params": {"splits": "season", "teamOrOpponent": "team"}},
    {"name": "team_agg_pbp", "path": "stats/team/agg-pbp", "params": {"splits": "season", "teamOrOpponent": "team"}},
    {"name": "opp_agg_box", "path": "stats/team/agg-box", "params": {"splits": "season", "teamOrOpponent": "opponent"}},
    {"name": "opp_agg_pbp", "path": "stats/team/agg-pbp", "params": {"splits": "season", "teamOrOpponent": "opponent"}},
  ],
  2: [
    {"name": "games", "path": "games", "params": {}},
    {"name": "player_game_box", "path": "stats/player/game-box", "params": {}},
    {"name": "team_game_box", "path": "stats/team/game-box", "params": {}},
    {"name": "on_off_agg", "path": "stats/on-off/agg", "params": {"splits": "season"}},
    {"name": "lineups_agg", "path": "stats/lineups/agg", "params": {}},
  ],
  3: [
    {"name": "player_game_pbp", "path": "stats/player/game-pbp", "params": {}},
    {"name": "team_game_pbp", "path": "stats/team/game-pbp", "params": {}},
    {"name": "lineups_game", "path": "stats/lineups/game", "params": {}},
    {"name": "possessions", "path": "stats/possessions", "params": {}},
    {"name": "chances", "path": "stats/chances", "params": {}},
  ],
  # Extra splits and style tables (pull with --tables)
  4: [
    {"name": "player_agg_box_conf", "path": "stats/player/agg-box", "params": {"splits": "confReg"}},
    {"name": "player_agg_pbp_conf", "path": "stats/player/agg-pbp", "params": {"splits": "confReg"}},
    {"name": "team_agg_box_conf", "path": "stats/team/agg-box", "params": {"splits": "confReg", "teamOrOpponent": "team"}},
    {"name": "team_agg_pbp_conf", "path": "stats/team/agg-pbp", "params": {"splits": "confReg", "teamOrOpponent": "team"}},
    {"name": "team_qualifier", "path": "stats/team/agg-by-qualifier", "params": {"splits": "season", "teamOrOpponent": "all"}},
  ],
}


# ---------------------------------------------------------------- requests

def get_key():
  key = os.environ.get("CBB_API_KEY")
  if not key:
    sys.exit("CBB_API_KEY is not set. See the setup notes at the top of this file.")
  return key


class BudgetExceeded(Exception):
  pass


class NetworkGiveUp(RuntimeError):
  """The server kept dropping the connection for this exact request."""
  pass


def requests_used():
  logged = 0
  if USAGE.exists():
    with open(USAGE) as f:
      logged = max(sum(1 for _ in f) - 1, 0)
  return PRIOR_USED + logged


def requests_left():
  return QUOTA - RESERVE - requests_used()


def log_request(url, params, status):
  DATA_DIR.mkdir(parents=True, exist_ok=True)
  new = not USAGE.exists()
  with open(USAGE, "a") as f:
    if new:
      f.write("time,path,status,params\n")
    path = url.replace(BASE_URL + "/", "")
    clean = json.dumps(params).replace('"', "'")
    f.write(f'{datetime.now().isoformat(timespec="seconds")},{path},{status},"{clean}"\n')


def api_get(session, url, params):
  """One GET with retries. Returns (records, meta)."""
  for attempt in range(1, MAX_RETRIES + 1):
    if requests_left() <= 0:
      raise BudgetExceeded(f"Budget reached ({requests_used()} of {QUOTA} used, {RESERVE} held in reserve).")
    try:
      res = session.get(url, params=params, timeout=90)
      log_request(url, params, res.status_code)
    except requests.RequestException as e:
      log_request(url, params, "network_error")
      wait = 2 ** attempt
      print(f"    network error ({e}); retrying in {wait}s")
      time.sleep(wait)
      continue

    if res.status_code == 200:
      body = res.json()
      if isinstance(body, dict) and isinstance(body.get("response"), dict):
        data = body["response"].get("data") or []
        meta = body["response"].get("meta") or {}
      else:
        data, meta = body, {}
      # docs: cursor is in meta.nextCursor on v3, and also in the X-Next-Cursor header
      if not meta.get("nextCursor") and res.headers.get("X-Next-Cursor"):
        meta["nextCursor"] = res.headers.get("X-Next-Cursor")
      return data, meta

    if res.status_code in (401, 403):
      sys.exit(f"Auth error {res.status_code}: {res.text[:300]}\nCheck the key, or it may have expired.")

    if res.status_code == 429 or res.status_code >= 500:
      retry_after = res.headers.get("Retry-After")
      wait = int(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
      print(f"    HTTP {res.status_code}; waiting {wait}s (attempt {attempt}/{MAX_RETRIES})")
      time.sleep(wait)
      continue

    # 400 / 404 etc: a bad param or an endpoint not in this key's plan
    raise RuntimeError(f"HTTP {res.status_code} for {url} {params}: {res.text[:300]}")

  raise NetworkGiveUp(f"Gave up after {MAX_RETRIES} attempts: {url} {params}")


def fetch_all(session, path, params, checkpoint=None):
  """Cursor-paginate through an endpoint. Returns a list of records.

  With a checkpoint name, every page is saved to data/partial/ as it arrives, so an
  interruption (Ctrl+C, network failure, budget stop) loses at most one page.
  Rerunning the same command resumes from the saved cursor.
  """
  url = f"{BASE_URL}/{path}"
  params = {**params, "limit": PAGE_LIMIT}
  records = []
  after = None
  page = 0

  pages_file = cursor_file = None
  if checkpoint:
    PARTIAL_DIR.mkdir(parents=True, exist_ok=True)
    pages_file = PARTIAL_DIR / f"{checkpoint}.jsonl"
    cursor_file = PARTIAL_DIR / f"{checkpoint}.cursor"
    if pages_file.exists() and cursor_file.exists():
      with open(pages_file, encoding="utf-8") as f:
        for line in f:
          records.extend(json.loads(line))
          page += 1
      after = cursor_file.read_text().strip() or None
      print(f"    resuming from saved progress: {page} pages, {len(records):,} rows already saved")
      if after is None and records:  # all pages were fetched before the interruption
        return records

  page_limit = START_PAGE_LIMIT
  while True:
    page += 1
    if after is not None:
      params["after"] = after
    params["limit"] = page_limit
    try:
      data, meta = api_get(session, url, params)
    except NetworkGiveUp:
      if page_limit <= MIN_PAGE_LIMIT:
        raise
      page_limit = max(MIN_PAGE_LIMIT, page_limit // 2)
      print(f"    this page keeps failing; retrying the same spot with smaller pages ({page_limit} rows)")
      page -= 1
      continue
    # once a smaller page size was needed, keep it for the rest of this table
    records.extend(data)
    after = meta.get("nextCursor")
    if pages_file:
      with open(pages_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(data) + "\n")
      cursor_file.write_text(after or "")
    print(f"    page {page:4d}  +{len(data):4d}  total {len(records):7d}")
    if page == 1:
      total = meta.get("count")
      if isinstance(total, int) and total > len(data):
        est = -(-total // PAGE_LIMIT)
        print(f"    meta.count = {total:,} rows -> about {est} requests total")
        if est - 1 > requests_left():
          raise BudgetExceeded(f"Needs ~{est} requests, only {requests_left()} left. Skipped.")
    if not after or not data or meta.get("hasMore") is False:
      break
    time.sleep(POLITE_SLEEP)
  return records


def clear_checkpoint(checkpoint):
  for ext in ("jsonl", "cursor"):
    f = PARTIAL_DIR / f"{checkpoint}.{ext}"
    if f.exists():
      f.unlink()


def to_frame(records):
  """Flatten JSON into a CSV-friendly DataFrame."""
  df = pd.json_normalize(records)
  for col in df.columns:
    if df[col].map(lambda v: isinstance(v, (list, dict))).any():
      df[col] = df[col].map(lambda v: json.dumps(v) if isinstance(v, (list, dict)) else v)
  return df


# ---------------------------------------------------------------- manifest

def log_manifest(table, comp, rows, cols, seconds, status):
  DATA_DIR.mkdir(parents=True, exist_ok=True)
  row = pd.DataFrame([{
    "pulled_at": datetime.now().isoformat(timespec="seconds"),
    "table": table,
    "competition_id": comp,
    "rows": rows,
    "cols": cols,
    "seconds": round(seconds, 1),
    "status": status,
  }])
  row.to_csv(MANIFEST, mode="a", header=not MANIFEST.exists(), index=False)


def pull_table(session, spec, comp=None):
  out_dir = RAW_DIR / spec["name"]
  out_dir.mkdir(parents=True, exist_ok=True)
  out_file = out_dir / (f"{comp}.csv" if comp is not None else "all.csv")
  label = f"{spec['name']}" + (f" [comp {comp}]" if comp is not None else "")

  if out_file.exists():
    print(f"  skip  {label} (already saved)")
    return

  params = dict(spec["params"])
  if comp is not None:
    params["competitionIds"] = comp

  print(f"  pull  {label}")
  t0 = time.perf_counter()
  try:
    checkpoint = f"{spec['name']}__{comp if comp is not None else 'all'}"
    records = fetch_all(session, spec["path"], params, checkpoint=checkpoint)
  except BudgetExceeded as e:
    print(f"  STOP  {label}: {e}")
    log_manifest(spec["name"], comp, 0, 0, time.perf_counter() - t0, f"budget: {str(e)[:120]}")
    raise
  except RuntimeError as e:
    print(f"  FAIL  {label}: {e}")
    log_manifest(spec["name"], comp, 0, 0, time.perf_counter() - t0, f"error: {str(e)[:120]}")
    return

  df = to_frame(records)
  if comp is not None and "competitionId" not in df.columns:
    df.insert(0, "competitionId", comp)
  df.to_csv(out_file, index=False)
  clear_checkpoint(checkpoint)
  secs = time.perf_counter() - t0
  print(f"  saved {label}: {len(df):,} rows x {df.shape[1]} cols in {secs:.1f}s")
  log_manifest(spec["name"], comp, len(df), df.shape[1], secs, "ok")


# ---------------------------------------------------------------- commands

def cmd_discover(session):
  """Test the key, then pull the global entity tables."""
  for spec in GLOBAL_TABLES:
    pull_table(session, spec)
  comps = pd.read_csv(RAW_DIR / "competitions" / "all.csv")
  print("\ncompetitions columns:", list(comps.columns))
  print(f"\nOpen {RAW_DIR / 'competitions' / 'all.csv'} and pick the competition IDs for the")
  print("D1 men's seasons you want, then run backfill with --comps.")
  print(comps.head(15).to_string())


def cmd_backfill(session, comps, tier, tables=None):
  if tables:
    all_specs = {s["name"]: s for t in COMP_TABLES.values() for s in t}
    unknown = [t for t in tables if t not in all_specs]
    if unknown:
      sys.exit(f"Unknown table(s): {unknown}. Options: {sorted(all_specs)}")
    specs = [all_specs[t] for t in tables]
  else:
    specs = [s for t in range(1, tier + 1) for s in COMP_TABLES[t]]
  for comp in comps:
    print(f"\n=== competition {comp} ===")
    for spec in specs:
      pull_table(session, spec, comp)


def cmd_probe(session, path, pairs):
  """Spend exactly 1 request: fetch 1 row and print the meta block."""
  params = dict(p.split("=", 1) for p in pairs)
  params["limit"] = 1
  data, meta = api_get(session, f"{BASE_URL}/{path}", params)
  print("meta:", json.dumps(meta, indent=2))
  if data:
    print("first row keys:", list(data[0].keys()))


def cmd_status():
  print(f"Requests used: {requests_used()} of {QUOTA}  (left before reserve: {requests_left()})")


def cmd_combine():
  """Stack every per-competition CSV into one file per table."""
  COMBINED_DIR.mkdir(parents=True, exist_ok=True)
  for table_dir in sorted(RAW_DIR.iterdir()):
    files = sorted(table_dir.glob("*.csv"))
    if not files:
      continue
    df = pd.concat((pd.read_csv(f, low_memory=False) for f in files), ignore_index=True)
    out = COMBINED_DIR / f"{table_dir.name}.csv"
    df.to_csv(out, index=False)
    print(f"  {table_dir.name}: {len(files)} file(s) -> {len(df):,} rows")


def main():
  parser = argparse.ArgumentParser(description="CBB Analytics API backfill to CSV")
  sub = parser.add_subparsers(dest="cmd", required=True)
  sub.add_parser("discover", help="test key and pull global entity tables")
  bf = sub.add_parser("backfill", help="pull per-competition tables")
  bf.add_argument("--comps", nargs="+", type=int, required=True, help="competition IDs")
  bf.add_argument("--tier", type=int, choices=[1, 2, 3], default=1, help="pull tiers 1..N")
  bf.add_argument("--tables", nargs="+", help="pull only these tables (overrides --tier)")
  bf.add_argument("--page-limit", type=int, default=PAGE_LIMIT,
                  help="rows per request, 100-1000 (smaller is slower but more reliable)")
  sub.add_parser("combine", help="stack raw CSVs into data/combined")
  sub.add_parser("status", help="show request budget (costs nothing)")
  pr = sub.add_parser("probe", help="1-request test: probe <path> key=value ...")
  pr.add_argument("path")
  pr.add_argument("pairs", nargs="*")
  args = parser.parse_args()

  if args.cmd == "combine":
    cmd_combine()
    return
  if args.cmd == "status":
    cmd_status()
    return

  global START_PAGE_LIMIT
  if getattr(args, "page_limit", None):
    START_PAGE_LIMIT = max(MIN_PAGE_LIMIT, min(PAGE_LIMIT, args.page_limit))
  session = requests.Session()
  session.headers.update({"X-API-Key": get_key()})

  try:
    if args.cmd == "discover":
      cmd_discover(session)
    elif args.cmd == "backfill":
      cmd_backfill(session, args.comps, args.tier, args.tables)
    elif args.cmd == "probe":
      cmd_probe(session, args.path, args.pairs)
  except BudgetExceeded as e:
    print(f"\nStopped: {e}")
  finally:
    cmd_status()


if __name__ == "__main__":
  main()
