# Predicting Transfer Success from Player and Team Playstyle

DSC 180A capstone, group D15: Owen McFadden, Siddhartha Sarvepally, Adrian Kong. Mentors: Rayan Saab and Bradley Voytek.

Our Quarter 1 Project describes every NCAA Division I men's basketball player-season since 2021-22 as a mix of 11 playing roles (Initiator PG, Combo Guard, Scoring Guard, Shooter, True Wing, Off-Ball Wing/4, Stretch 4, Bruiser 4, Small Ball Big, True 5, Stretch 5). The roles are built only from stylistic statistics, so they describe how a player plays rather than how well. The method and results are documented in [pooled_archetypes/PLAYER_ARCHETYPES.md](pooled_archetypes/PLAYER_ARCHETYPES.md) and [pooled_archetypes/ARCHETYPE_RESULTS.md](pooled_archetypes/ARCHETYPE_RESULTS.md).

## Repository layout

```
run.py                     reproduces the Quarter 1 results (one command)
paths.py                   finds the data folder and loads tables
local_paths.example.py     template for your own local_paths.py
requirements-archetypes.txt
SETUP.md                   detailed setup notes for our group
data_pipeline/             scripts that rebuild the data folder from the CBB Analytics API
pooled_archetypes/         the 11-role model: notebook, fit script, and write-ups
```

## 1. Get the data

All data comes from the [CBB Analytics](https://cbbanalytics.com) REST API. The data is licensed, so it is **not** included in this repository and must never be committed to it. There are two ways to get it.

**Option A: you have access to our shared data folder.** Download the "CBB Analytics Data" folder from our group's Google Drive and skip to step 2. See [SETUP.md](SETUP.md) for details.

**Option B: rebuild it from the API.** You need your own CBB Analytics API key. Set it as an environment variable (never paste it into a file):

```
setx CBB_API_KEY "your_key"            # Windows, then reopen the terminal
export CBB_API_KEY="your_key"          # Mac/Linux
```

Then, from the repo root, pull the raw tables and build the data folder. Our data uses these eight seasons:

| Season | Competition ID |
| --- | --- |
| 2025-26 | 41097 |
| 2024-25 | 38409 |
| 2023-24 | 36046 |
| 2022-23 | 33533 |
| 2021-22 | 30629 |
| 2020-21 | 27693 |
| 2019-20 | 24996 |
| 2018-19 | 22850 |

```
python data_pipeline/cbb_backfill.py discover
python data_pipeline/cbb_backfill.py backfill --comps 41097 38409 36046 33533 30629 27693 24996 22850 --tables player_agg_box player_agg_pbp team_agg_box team_agg_pbp games team_game_box player_agg_box_conf team_agg_box_conf team_agg_pbp_conf team_qualifier
python data_pipeline/cbb_backfill.py backfill --comps 41097 38409 36046 --tables player_game_box lineups_agg
python data_pipeline/make_clean_tables.py
python data_pipeline/make_share_package.py
```

The backfill saves the raw pulls to `data/cbb_api/raw/` and can be re-run safely: finished tables are skipped, and an interrupted table resumes where it stopped. Run `python data_pipeline/cbb_backfill.py status` to check how many API requests you have left. The last command writes the finished data folder to `data/cbb_api/upload/`. Everything under `data/` is gitignored.

## 2. Install the software

Use Python 3.12. We recommend a fresh conda or virtual environment:

```
conda create -n capstone python=3.12
conda activate capstone
pip install -r requirements-archetypes.txt
```

## 3. Point the code at the data

Copy `local_paths.example.py` to `local_paths.py` and set `DATA_DIR` to the data folder from step 1 (the folder containing `README.md` and `players_full.csv.gz`). If you used Option B, that is `data/cbb_api/upload` inside the repo. `local_paths.py` is gitignored.

Check that every file is found:

```
python paths.py
```

## 4. Reproduce the results

```
python run.py
```

This runs the 11-role notebook from top to bottom (a few minutes) and writes:

- `local_outputs/pooled_archetypes/results/player_archetype_results.csv`: the 11 role weights and top three roles for each of the 16,723 player-seasons
- `local_outputs/pooled_archetypes/01_player_archetypes_eda_executed.ipynb`: the notebook with all of its outputs

`local_outputs/` is gitignored because the results are derived from licensed data.

## 5. AI Use
AI and human contributions

The research question, data pull, 11-role model design (roles, anchor players, film review, feature groups and tuning), and all final analysis decisions are our group's work. We used Claude (Anthropic) to help merge branches into main, make our data pipeline scripts safe to publish, and write run.py, this README, and scripts for the report's stability and feasibility checks. We reviewed and tested all AI-written code on our data before using it. Details, including the prompts we used and how each piece was tested, are in AI_USE.md.
