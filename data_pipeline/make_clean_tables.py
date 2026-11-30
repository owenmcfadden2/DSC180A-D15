"""
Build clean, presentation-ready tables from the raw CBB Analytics pulls.

Step 2 of the data pipeline (after cbb_backfill.py). Reads the raw pulls from
data/cbb_api/raw/ and writes to data/cbb_api/clean/ (both gitignored). Set
CBB_RAW_DIR to use a different base folder, the same way as cbb_backfill.py.

Writes:
  players.csv / players_full.csv   one row per player-season (D1 men, 2018-19 on)
  teams.csv / teams_full.csv       one row per team-season
  conferences.csv                  conference strength, rank, tier per season
  transfers.csv                    one row per transfer (200+ min before), before and after
  data_dictionary.csv              every column in every table, defined in plain English

Never hand-edit these files: rerun this script instead. No API requests.
  python data_pipeline/make_clean_tables.py
"""

import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE = Path(os.environ.get("CBB_RAW_DIR", REPO_ROOT / "data" / "cbb_api"))
RAW = BASE / "raw"
CLEAN = BASE / "clean"
MIN_MINS = 200

# Kinds control formatting:
#   id/text: as is | int: whole number | pct: x100, 1 decimal | n1/n2/n3: decimals
# (raw column, clean name, kind, definition)

PLAYER_COLS = [
  ("playerId", "Player ID", "id", "CBB Analytics player ID (stable across seasons and schools)"),
  ("teamId", "Team ID", "id", "CBB Analytics team ID"),
  ("season_label", "Season", "text", "Season, e.g. 2025-26"),
  ("fullName", "Player", "text", "Player name"),
  ("teamMarket", "Team", "text", "School"),
  ("conf_name", "Conference", "text", "Conference that season"),
  ("conf_tier", "Conf Tier", "text", "Conference tier that season: High (top 6 by strength), Mid (7-12), Low"),
  ("position", "Pos", "text", "Position (CBB Analytics uses G or F; centers are F)"),
  ("classYr", "Class", "text", "Class year"),
  ("height", "Height (in)", "int", "Height in inches"),
  ("height_ft", "Height", "text", "Height in feet and inches"),
  ("isTransfer", "Transfer In", "text", "Yes if he transferred into this team before this season"),
  ("portalStatus", "Portal After Season", "text", "Transfer portal status after this season, if he entered"),
  ("gp", "G", "int", "Games played"),
  ("gs", "GS", "int", "Games started"),
  ("mins", "Min", "int", "Total minutes"),
  ("minsPg", "Min/G", "n1", "Minutes per game"),
  ("min_share", "Min Share %", "pct", "Share of available team minutes he played"),
  ("ptsScoredPg", "Pts/G", "n1", "Points per game"),
  ("rebPg", "Reb/G", "n1", "Rebounds per game"),
  ("astPg", "Ast/G", "n1", "Assists per game"),
  ("stlPg", "Stl/G", "n1", "Steals per game"),
  ("blkPg", "Blk/G", "n1", "Blocks per game"),
  ("tovPg", "TO/G", "n1", "Turnovers per game"),
  ("ptsScoredP40", "Pts/40", "n1", "Points per 40 minutes"),
  ("rebP40", "Reb/40", "n1", "Rebounds per 40 minutes"),
  ("astP40", "Ast/40", "n1", "Assists per 40 minutes"),
  ("usagePct", "Usage %", "pct", "Share of team possessions he used while on the floor"),
  ("tsPct", "TS %", "pct", "True shooting: scoring efficiency including 3s and free throws"),
  ("efgPct", "eFG %", "pct", "Effective FG%: field goal % with 3s weighted 1.5x"),
  ("fg2Pct", "2P %", "pct", "Two-point field goal %"),
  ("fg3Pct", "3P %", "pct", "Three-point field goal %"),
  ("ftPct", "FT %", "pct", "Free throw %"),
  ("fga3Rate", "3PA Rate %", "pct", "Share of his shots that were 3s"),
  ("ftaRate", "FT Rate", "n2", "Free throw attempts per field goal attempt"),
  ("orbPct", "OReb %", "pct", "Share of available offensive rebounds he grabbed"),
  ("drbPct", "DReb %", "pct", "Share of available defensive rebounds he grabbed"),
  ("astPct", "Ast %", "pct", "Share of teammate baskets he assisted while on the floor"),
  ("tovPct", "TO %", "pct", "Turnovers per 100 plays he used"),
  ("stlPct", "Stl %", "pct", "Share of opponent possessions ending in his steal"),
  ("blkPct", "Blk %", "pct", "Share of opponent 2PA he blocked"),
  ("astTov", "Ast/TO", "n2", "Assist to turnover ratio"),
  ("atr2FgaFreq", "Rim Shot %", "pct", "Share of his shots taken at the rim"),
  ("paint2FgaFreq", "Paint Shot %", "pct", "Share of his shots in the paint (non-rim)"),
  ("mid2FgaFreq", "Midrange Shot %", "pct", "Share of his shots from midrange"),
  ("c3FgaFreq", "Corner 3 Shot %", "pct", "Share of his shots that were corner 3s"),
  ("atb3FgaFreq", "Above Break 3 Shot %", "pct", "Share of his shots that were above-the-break 3s"),
  ("atr2FgPct", "Rim FG %", "pct", "FG% at the rim"),
  ("mid2FgPct", "Midrange FG %", "pct", "FG% from midrange"),
  ("c3FgPct", "Corner 3 FG %", "pct", "FG% on corner 3s"),
  ("atb3FgPct", "Above Break 3 FG %", "pct", "FG% on above-the-break 3s"),
  ("fgmAstdPct", "Assisted Makes %", "pct", "Share of his made shots that were assisted (low = self-creator)"),
  ("fgaFreqTr", "Transition Shot %", "pct", "Share of his shots in transition"),
  ("ortgPlayer", "ORtg", "n1", "Offensive rating: points produced per 100 possessions"),
  ("drtgPlayer", "DRtg", "n1", "Defensive rating: points allowed per 100 possessions (lower is better)"),
  ("per", "PER", "n1", "Player efficiency rating (league average about 15)"),
  ("warp", "WARP", "n2", "Wins above replacement player (season total; favors bigs)"),
  ("warpP40", "WARP/40", "n3", "WARP per 40 minutes (favors bigs)"),
  ("ws", "Win Shares", "n2", "Win shares (season total)"),
  ("cpmBoxTm", "CPM", "n2", "Box-score plus-minus: impact per 100 possessions vs. average (position balanced)"),
  ("ocpmBoxTm", "O-CPM", "n2", "Offensive part of CPM"),
  ("dcpmBoxTm", "D-CPM", "n2", "Defensive part of CPM"),
  ("rapm", "RAPM", "n2", "Regularized adjusted plus-minus: on-court impact per 100 possessions"),
  ("orapm", "O-RAPM", "n2", "Offensive part of RAPM"),
  ("drapm", "D-RAPM", "n2", "Defensive part of RAPM"),
]

TEAM_COLS = [
  ("teamId", "Team ID", "id", "CBB Analytics team ID"),
  ("season_label", "Season", "text", "Season"),
  ("teamMarket", "Team", "text", "School"),
  ("conf_name", "Conference", "text", "Conference that season"),
  ("conf_tier", "Conf Tier", "text", "Conference tier that season"),
  ("overallWins", "W", "int", "Wins"),
  ("overallLosses", "L", "int", "Losses"),
  ("confWins", "Conf W", "int", "Conference wins"),
  ("confLosses", "Conf L", "int", "Conference losses"),
  ("netRanking", "NET Rank", "int", "NCAA NET ranking"),
  ("netRtgAdj", "Adj Net Rtg", "n1", "Opponent-adjusted net rating per 100 possessions (main strength measure)"),
  ("ortgAdj", "Adj ORtg", "n1", "Opponent-adjusted points scored per 100 possessions"),
  ("drtgAdj", "Adj DRtg", "n1", "Opponent-adjusted points allowed per 100 possessions (lower is better)"),
  ("sos", "SOS", "n2", "Strength of schedule"),
  ("paceAdj", "Adj Pace", "n1", "Opponent-adjusted possessions per 40 minutes"),
  ("heightTm", "Avg Height (in)", "n1", "Minutes-weighted average height in inches"),
  ("fga3Rate", "3PA Rate %", "pct", "Share of team shots that were 3s"),
  ("efgPct", "eFG %", "pct", "Team effective FG%"),
  ("tovPct", "TO %", "pct", "Turnovers per 100 plays"),
  ("orbPct", "OReb %", "pct", "Offensive rebound rate"),
  ("ftaRate", "FT Rate", "n2", "Free throw attempts per field goal attempt"),
  ("tm_atr2FgaFreq", "Rim Shot %", "pct", "Share of team shots at the rim"),
  ("tm_mid2FgaFreq", "Midrange Shot %", "pct", "Share of team shots from midrange"),
  ("tm_c3FgaFreq", "Corner 3 Shot %", "pct", "Share of team shots that were corner 3s"),
  ("tm_atb3FgaFreq", "Above Break 3 Shot %", "pct", "Share of team shots that were above-the-break 3s"),
  ("tm_fgaFreqTr", "Transition Shot %", "pct", "Share of team shots in transition"),
  ("tm_fgmAstdPct", "Assisted Makes %", "pct", "Share of team makes that were assisted"),
  ("tm_oSecsPerPoss", "Sec/Poss", "n1", "Average seconds per offensive possession"),
  ("minsContinuityPct", "Min Continuity %", "pct", "Share of minutes played by players returning from last season's roster"),
  ("minsBenchPct", "Bench Min %", "pct", "Share of minutes played by bench players"),
]

TRANSFER_STATS = [
  ("minsPg", "Min/G", "n1"), ("usagePct", "Usage %", "pct"), ("tsPct", "TS %", "pct"),
  ("ptsScoredP40", "Pts/40", "n1"), ("ortgPlayer", "ORtg", "n1"), ("drtgPlayer", "DRtg", "n1"),
  ("cpmBoxTm", "CPM", "n2"), ("rapm", "RAPM", "n2"),
]

# ---------------------------------------------------------------- helpers

# Fields dropped from the full tables: system bookkeeping, not data
SYSTEM_FIELDS = {"_id", "gender", "scope", "tournamentId", "hasImage", "updated", "updatedDate"}

GLOSSARY = "https://cbbanalytics.com/resources/glossary"

TOKENS = {
  "fga": "FGA", "fgm": "FGM", "fg": "FG", "fga2": "2PA", "fgm2": "2PM", "fga3": "3PA", "fgm3": "3PM",
  "fg2": "2P", "fg3": "3P", "fta": "FTA", "ftm": "FTM", "ft": "FT", "pts": "Pts", "ast": "Ast",
  "reb": "Reb", "orb": "OReb", "drb": "DReb", "stl": "Stl", "blk": "Blk", "blkd": "Blocked",
  "tov": "TO", "pf": "PF", "pfd": "Fouls Drawn", "mins": "Min", "poss": "Poss", "pct": "%",
  "freq": "Freq %", "p40": "/40", "pg": "/G", "p100": "/100", "tm": "Team", "agst": "Opp",
  "atr2": "Rim", "paint2": "Paint", "mid2": "Midrange", "c3": "Corner 3", "atb3": "Above Break 3",
  "tr": "Transition", "hc": "Halfcourt", "pb": "Putback", "pbk": "Putback", "ortg": "ORtg",
  "drtg": "DRtg", "rtg": "Rtg", "gp": "G", "gs": "GS", "efg": "eFG", "ts": "TS", "nba": "NBA",
  "nba3": "NBA 3", "sfl": "Shooting Foul", "sfl2": "2PT Shooting Foul", "sfl3": "3PT Shooting Foul",
  "chnc": "Chances", "secs": "Sec", "avg": "Avg", "dist": "Dist", "adj": "Adj", "wtd": "Wtd",
  "expnc": "Experience", "cpm": "CPM", "ocpm": "O-CPM", "dcpm": "D-CPM", "rapm": "RAPM",
  "warp": "WARP", "ws": "WS", "ows": "OWS", "dws": "DWS", "tsa": "TS Att",
  "pitp": "Paint Pts", "scp": "2nd Chance Pts", "fbpts": "Fast Break Pts", "potov": "Pts Off TO",
  "opf": "Off Fouls", "dpf": "Def Fouls", "tf": "Tech Fouls", "opfd": "Off Fouls Drawn",
  "aoop": "Alley-Oop", "astd": "Assisted", "pps": "Pts/Shot", "ppc": "Pts/Chance",
  "indvl": "Individual", "pbp": "(PBP)", "cy": "Class Yr", "ht": "Height",
  "lc3": "Left Corner 3", "rc3": "Right Corner 3", "lw3": "Left Wing 3", "rw3": "Right Wing 3",
  "tok3": "Top of Key 3", "heave3": "Heave 3", "lb2": "Left Baseline 2", "rb2": "Right Baseline 2",
  "le2": "Left Elbow 2", "re2": "Right Elbow 2", "sht2": "Short 2", "med2": "Medium 2",
  "lng2": "Long 2", "sht3": "Short 3", "lng3": "Long 3", "a": "Assisted", "u": "Unassisted",
}

# Whole-field names where token-by-token naming reads badly
FIELD_NAMES = {
  "dblDbl": "Double-Doubles", "trplDbl": "Triple-Doubles", "and1on2s": "And1s on 2s",
  "and1on3s": "And1s on 3s", "and1Pct3P": "And1 % on 3s", "shotAtt2P": "2PT Shot Att",
  "shotAtt3P": "3PT Shot Att", "fta1a1": "FTA 1-and-1", "ftm1a1": "FTM 1-and-1",
  "ft1a1Pct": "FT % 1-and-1", "ocpmBoxRaw": "O-CPM Box Raw", "dcpmBoxRaw": "D-CPM Box Raw",
  "minsTmBy5": "Team Min / 5", "paceLg": "League Pace", "paceTm": "Team Pace",
  "isQualArray": "Qualified Flags", "paint2Pts": "Paint Zone Pts",
}


def auto_name(col):
  if col in FIELD_NAMES:
    return FIELD_NAMES[col]
  parts = re.findall(r"[a-z]+(?:\d+[a-z]*)?|[A-Z][a-z]*(?:\d+[a-z]*)?|\d+", col)
  words = [TOKENS.get(p.lower(), p[:1].upper() + p[1:]) for p in parts] or [col]
  name = " ".join(words).replace(" /", "/")
  name = re.sub(r"(\d+)to (\d+)", r"\1-\2", name)                       # 1to 9 -> 1-9
  name = re.sub(r"\b(Up|Down|For|Pts|Secs)(\d)", r"\1 \2", name)         # Down5 -> Down 5
  name = re.sub(r"\bAgst(\d)", r"Opp \1", name)
  name = re.sub(r"(\d+) Plus\b", r"\1+", name)                            # 20 Plus -> 20+
  return name


# Sections, in the order they appear in the full tables
SECTION_ORDER = [
  "Core", "Info & Status", "Counting Totals", "Per Game / 40 / 100", "Rates & Percentages",
  "Impact Metrics", "Adjusted Ratings & Strength", "Opponent Stats", "Margins (Team minus Opp)",
  "Roster Composition & Experience", "Shot Zones", "Shot Clock Splits", "Shot Types & Context",
  "Assisted vs Unassisted", "Fouls & Free Throws", "Rebounding Detail", "Defense & Runs",
  "Turnover Types", "Game Flow & Possessions", "Milestones", "Coach's Challenges",
]

ZONE_KEYS = ("atr2", "paint2", "mid2", "c3", "atb3", "rim3s", "lane2", "lb2", "rb2", "le2", "re2",
             "lc3", "rc3", "lw3", "rw3", "tok3", "heave3", "behindHoop", "slp2", "srp2", "flp2",
             "frp2", "sht2", "med2", "lng2", "sht3", "lng3", "left", "right", "center", "ShotDists",
             "AvgDist")


def section_of(raw):
  low = raw.lower()
  has = lambda *keys: any(k.lower() in low for k in keys)
  if raw in ("isQualified", "minsThreshold", "isQualArray", "isOffense", "jerseyNum", "teamName") \
      or raw.endswith("Id") or "Market" in raw or has("draft", "transfer", "portal"):
    return "Info & Status"
  if re.search(r"S(01|12|23)$", raw):
    return "Shot Clock Splits"
  if has("challenge"):
    return "Coach's Challenges"
  if has(*ZONE_KEYS):
    return "Shot Zones"
  if has("ledTeamIn", "ledGameIn", "dblDbl", "trplDbl", "fiveBy", "pts20"):
    return "Milestones"
  if raw.startswith("tov") and raw not in ("tov", "tovPct", "tovPg", "tovP40", "tovP100", "tovTm",
                                           "tovAgst", "tovDiff", "tovPctAgst", "tovPctAdj", "tovPctAdjGap"):
    return "Turnover Types"
  if has("dunk", "layup", "aoop", "att1", "att2", "att3P", "nba", "goodTake") \
      or re.search(r"(Hc|Tr|Pb)(?=[A-Z]|$)", raw):
    return "Shot Types & Context"
  if re.search(r"(A|U)(Pg|P40|P100)?$", raw) or has("astd", "pctAst", "ast2", "ast3", "ptsCreated",
                                                      "ptsScoredU"):
    return "Assisted vs Unassisted"
  if has("sfl", "and1", "ffl", "fl1", "fl2", "eject", "foulOut", "dffl", "opf", "dpf", "tf",
         "ftRatio", "nonZone", "ft1", "ft2", "ft3", "fta1", "fta2", "fta3", "ftm1", "ftm2", "ftm3"):
    return "Fouls & Free Throws"
  if has("selfOrb", "orbFg", "orbFt", "drbFg", "drbFt", "blkRcv"):
    return "Rebounding Detail"
  if has("stl2", "stl3", "jbStl", "blk2", "blk3", "indvl", "stops", "kill", "streaks", "longestStop"):
    return "Defense & Runs"
  if has("secs", "chnc", "minsUp", "minsDown", "minsTied", "inPoss", "outPoss", "pctMins", "winsDown",
         "winsNo", "winsWire", "lossesUp", "lossesNo", "lossesWire", "winPctExp"):
    return "Game Flow & Possessions"
  if re.search(r"(Fr|So|Jr|Sr|NoCy)(Pg|Pct)?$", raw) or has("bench", "starter", "expnc", "returner",
                                                            "continuity", "retained", "priorTeamMins",
                                                            "teamPlayerMins", "minsHt", "heightTm"):
    return "Roster Composition & Experience"
  if has("Adj", "sos", "netRanking"):
    return "Adjusted Ratings & Strength"
  if raw.endswith("Diff"):
    return "Margins (Team minus Opp)"
  if "Agst" in raw:
    return "Opponent Stats"
  if re.search(r"(Pg|P40|P100)$", raw):
    return "Per Game / 40 / 100"
  if has("ws", "cpm", "rapm", "warp", "vps", "ppr", "plusMinus") or raw in ("per", "eff"):
    return "Impact Metrics"
  if re.search(r"(Pct|Rate|Ratio|astTov|stlTov|PerPf|PerFga|Eff|Usage)", raw) or raw.startswith("pct") \
      or raw in ("pace", "ortg", "drtg", "netRtg"):
    return "Rates & Percentages"
  return "Counting Totals"


def is_pct_field(col):
  return col.endswith("Pct") or "Freq" in col or col.endswith("PctPts")


def full_table(df, spec, dictionary, table, extra_cols):
  """Curated readable columns first, then every remaining field with an auto-generated name."""
  start = len(dictionary)
  core = fmt(df, spec, dictionary, table)
  for d in dictionary[start:]:
    d["section"] = "Core"
  used = {raw for raw, *_ in spec} | set(core.columns)
  names = set(core.columns)
  extra = {}
  extra_dict = []
  order = {name: i for i, name in enumerate(SECTION_ORDER)}
  extra_cols = sorted(extra_cols, key=lambda c: order.get(section_of(c), len(order)))
  for raw in extra_cols:
    if raw in used or raw in SYSTEM_FIELDS or raw not in df.columns:
      continue
    name = auto_name(raw)
    if name in names:
      name = f"{name} [{raw}]"
    names.add(name)
    v = df[raw]
    if pd.api.types.is_numeric_dtype(v) and v.dtype != bool:
      if is_pct_field(raw) and v.abs().max() <= 1.5:
        v = (v * 100).round(1)
      elif pd.api.types.is_float_dtype(v):
        v = v.round(3)
    extra[name] = v
    extra_dict.append(dict(table=table, column=name, section=section_of(raw),
                           definition=f"CBB Analytics field {raw} (see {GLOSSARY})", source_field=raw))
  dictionary.extend(extra_dict)
  return pd.concat([core, pd.DataFrame(extra, index=df.index)], axis=1)

def load(name):
  files = sorted((RAW / name).glob("*.csv"))
  return pd.concat((pd.read_csv(f, low_memory=False) for f in files), ignore_index=True)


def first_scope(df):
  if "scope" in df.columns and df["scope"].nunique() > 1:
    df = df[df["scope"] == ("season" if "season" in set(df["scope"]) else df["scope"].mode()[0])]
  if "isOffense" in df.columns and df["isOffense"].nunique() > 1:
    df = df[df["isOffense"].astype(str).str.lower().isin(["true", "1"])]
  return df


def season_label(season):
  return f"{int(season) - 1}-{str(int(season))[-2:]}"


def height_ft(h):
  return f"{int(h) // 12}'{int(h) % 12}\"" if pd.notna(h) else np.nan


def yes_no(s):
  return s.map(lambda v: "Yes" if str(v).lower() in ("true", "1", "1.0") else "No")


def fmt(df, spec, dictionary, table):
  """Select, rename, and format columns; record each in the dictionary."""
  out = pd.DataFrame(index=df.index)
  for raw, name, kind, desc in spec:
    if raw not in df.columns:
      continue
    v = df[raw]
    if kind == "pct":
      v = pd.to_numeric(v, errors="coerce")
      if v.abs().max() <= 1.5:  # stored as a fraction
        v = v * 100
      v = v.round(1)
    elif kind == "int":
      v = pd.to_numeric(v, errors="coerce").round(0).astype("Int64")
    elif kind in ("n1", "n2", "n3"):
      v = pd.to_numeric(v, errors="coerce").round(int(kind[1]))
    out[name] = v
    dictionary.append(dict(table=table, column=name, definition=desc, source_field=raw))
  return out


# ---------------------------------------------------------------- build

def main():
  CLEAN.mkdir(parents=True, exist_ok=True)
  dictionary = []

  comps = pd.read_csv(RAW / "competitions" / "all.csv")
  season_of = dict(zip(comps["competitionId"], comps["season"]))
  confs = pd.read_csv(RAW / "conferences" / "all.csv")
  conf_name = confs.drop_duplicates("conferenceId").set_index("conferenceId")["conferenceShortName"]

  # ---- teams (needed first for conference strength)
  tb = first_scope(load("team_agg_box"))
  tp = first_scope(load("team_agg_pbp")).drop_duplicates(["competitionId", "teamId"]).copy()
  tp_keep = ["atr2FgaFreq", "mid2FgaFreq", "c3FgaFreq", "atb3FgaFreq", "fgaFreqTr", "fgmAstdPct", "oSecsPerPoss"]
  present = [c for c in tp_keep if c in tp.columns]  # curated copies used by teams.csv
  tp = pd.concat([tp, tp[present].add_prefix("tm_")], axis=1)
  tp_extra = [c for c in tp.columns if c not in tb.columns and c not in ("competitionId", "teamId")]
  teams = tb.drop_duplicates(["competitionId", "teamId"]).merge(
    tp[["competitionId", "teamId"] + tp_extra], on=["competitionId", "teamId"], how="left").copy()
  team_extra = [c for c in tb.columns if c not in ("competitionId", "teamId", "teamMarket")] + \
               [c for c in tp_extra if not c.startswith("tm_")]
  teams["season"] = teams["competitionId"].map(season_of)
  teams["season_label"] = teams["season"].map(season_label)
  teams["conf_name"] = teams["conferenceId"].map(conf_name)

  # ---- conferences: strength = average team Adj Net Rating; top 6 High, 7-12 Mid
  strength = "netRtgAdj" if "netRtgAdj" in teams.columns else "netRtg"
  conf = (teams.groupby(["season", "conferenceId"])
          .agg(teams_n=("teamId", "nunique"), strength=(strength, "mean")).reset_index())
  conf["rank"] = conf.groupby("season")["strength"].rank(ascending=False, method="first").astype(int)
  conf["tier"] = np.select([conf["rank"] <= 6, conf["rank"] <= 12], ["High", "Mid"], "Low")
  conf["season_label"] = conf["season"].map(season_label)
  conf["conf_name"] = conf["conferenceId"].map(conf_name)
  tier_of = conf.set_index(["season", "conferenceId"])["tier"]
  teams["conf_tier"] = [tier_of.get((s, c)) for s, c in zip(teams["season"], teams["conferenceId"])]

  conf_rows = conf[["season", "season_label", "conf_name", "teams_n", "strength", "rank", "tier"]].copy()
  conf_rows["ranking_source"] = "Data (avg Adj Net Rtg)"

  conf_spec = [
    ("season_label", "Season", "text", "Season"),
    ("conf_name", "Conference", "text", "Conference"),
    ("teams_n", "Teams", "int", "Number of D1 teams"),
    ("strength", "Avg Adj Net Rtg", "n2", "Average opponent-adjusted net rating of member teams"),
    ("rank", "Rank", "int", "Conference rank that season"),
    ("tier", "Tier", "text", "High (rank 1-6), Mid (7-12), Low (13+)"),
    ("ranking_source", "Ranking Source", "text", "How the rank was set"),
  ]
  conf_rows = conf_rows.sort_values(["season", "rank"], ascending=[False, True])
  fmt(conf_rows, conf_spec, dictionary, "conferences.csv").to_csv(CLEAN / "conferences.csv", index=False)

  teams = teams.sort_values(["season", strength], ascending=[False, False])
  fmt(teams, TEAM_COLS, dictionary, "teams.csv").to_csv(CLEAN / "teams.csv", index=False)
  full_table(teams, TEAM_COLS, dictionary, "teams_full.csv", team_extra).to_csv(CLEAN / "teams_full.csv", index=False)

  # ---- players
  pb = first_scope(load("player_agg_box"))
  pb = pb[pb["gender"] == "MALE"] if "gender" in pb.columns else pb
  pp = first_scope(load("player_agg_pbp"))
  pp_keep = [c for c in pp.columns if c not in pb.columns]  # pbp fields not already in box
  pp = pp[["competitionId", "teamId", "playerId"] + pp_keep].drop_duplicates(["competitionId", "teamId", "playerId"])
  ps = pb.merge(pp, on=["competitionId", "teamId", "playerId"], how="left").copy()
  ps["season"] = ps["competitionId"].map(season_of)
  ps["season_label"] = ps["season"].map(season_label)
  ps["conf_name"] = ps["conferenceId"].map(conf_name)
  ps["conf_tier"] = [tier_of.get((s, c)) for s, c in zip(ps["season"], ps["conferenceId"])]
  ps["min_share"] = ps["mins"] / ps["minsTmBy5"]
  ps["height_ft"] = ps["height"].map(height_ft)
  ps["isTransfer"] = yes_no(ps["isTransfer"])
  ps = ps.sort_values(["season", "teamMarket", "mins"], ascending=[False, True, False])
  players = fmt(ps, PLAYER_COLS, dictionary, "players.csv")
  players.to_csv(CLEAN / "players.csv", index=False)
  id_like = {"competitionId", "teamId", "playerId", "teamMarket", "fullName", "conferenceId",
             "season", "season_label", "conf_name", "conf_tier", "min_share", "height_ft"}
  player_extra = [c for c in pb.columns if c not in id_like] + [c for c in pp_keep if c not in id_like]
  full_table(ps, PLAYER_COLS, dictionary, "players_full.csv", player_extra).to_csv(
    CLEAN / "players_full.csv", index=False)

  # ---- transfers: same player, consecutive seasons, different team (200+ min before)
  main_rows = ps.sort_values("mins", ascending=False).drop_duplicates(["season", "playerId"])
  pre = main_rows.assign(season_next=main_rows["season"] + 1)
  t = pre.merge(main_rows, left_on=["playerId", "season_next"], right_on=["playerId", "season"],
                suffixes=("_b", "_a"))
  t = t[(t["teamId_b"] != t["teamId_a"]) & (t["mins_b"] >= MIN_MINS)].copy()
  t["move"] = t["conf_tier_b"].fillna("?") + " to " + t["conf_tier_a"].fillna("?")
  tr = pd.DataFrame({
    "Player ID": t["playerId"],
    "Season Transferred Into": t["season_label_a"],
    "Player": t["fullName_a"],
    "Pos": t["position_a"],
    "Class": t["classYr_a"],
    "From Team": t["teamMarket_b"],
    "From Conference": t["conf_name_b"],
    "From Tier": t["conf_tier_b"],
    "To Team": t["teamMarket_a"],
    "To Conference": t["conf_name_a"],
    "To Tier": t["conf_tier_a"],
    "Move": t["move"],
    "Played 200+ Min After": yes_no(t["mins_a"] >= MIN_MINS),
  })
  for d in [
    ("Player ID", "id", "CBB Analytics player ID"),
    ("Season Transferred Into", "text", "First season at the new school"),
    ("Player", "text", "Player name"), ("Pos", "text", "Position"), ("Class", "text", "Class year at new school"),
    ("From Team", "text", "School he left"), ("From Conference", "text", "Conference he left"),
    ("From Tier", "text", "Tier of the conference he left"), ("To Team", "text", "School he joined"),
    ("To Conference", "text", "Conference he joined"), ("To Tier", "text", "Tier of the conference he joined"),
    ("Move", "text", "Tier change, e.g. Low to High"),
    ("Played 200+ Min After", "text", "Yes if he played 200+ minutes at the new school (after-stats are reliable)"),
  ]:
    dictionary.append(dict(table="transfers.csv", column=d[0], definition=d[2], source_field=""))
  for raw, name, kind in TRANSFER_STATS:
    for side, label in (("b", "Before"), ("a", "After")):
      v = pd.to_numeric(t[f"{raw}_{side}"], errors="coerce")
      if kind == "pct" and v.abs().max() <= 1.5:
        v = v * 100
      tr[f"{name} {label}"] = v.round(1 if kind in ("pct", "n1") else 2)
    tr[f"{name} Change"] = (tr[f"{name} After"] - tr[f"{name} Before"]).round(2)
    for label in ("Before", "After", "Change"):
      dictionary.append(dict(table="transfers.csv", column=f"{name} {label}",
                             definition=f"{name}: {label.lower()} the transfer", source_field=raw))
  tr = tr.sort_values(["Season Transferred Into", "CPM Before"], ascending=[False, False])
  tr.to_csv(CLEAN / "transfers.csv", index=False)

  dd = pd.DataFrame(dictionary)
  if "section" not in dd:
    dd["section"] = ""
  dd = dd[["table", "section", "column", "definition", "source_field"]]
  dd.to_csv(CLEAN / "data_dictionary.csv", index=False)

  print(f"Wrote {CLEAN}:")
  for f in sorted(CLEAN.glob("*.csv")):
    d = pd.read_csv(f, nrows=0)
    n = sum(1 for _ in open(f, encoding="utf-8")) - 1
    print(f"  {f.name:28s} {n:7,d} rows  {len(d.columns):3d} columns")


if __name__ == "__main__":
  main()
