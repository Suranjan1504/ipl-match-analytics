"""
IPL Analytics - Day 3: Player Impact Index (PII)
------------------------------------------------
Problem with raw stats: 30 off 20 balls in the 2008 powerplay is NOT the same as
30 off 20 in the 2024 death overs. Raw runs/wickets ignore context.

Method: "Runs Above Average", adjusted for season + phase (Powerplay/Middle/Death)
  Batting  impact per ball = (runs - avg runs/ball)  - (out - avg out-rate) * WICKET_VALUE
  Bowling  impact per ball = (avg runs/ball - runs conceded) + (wicket - avg wkt-rate) * WICKET_VALUE
  WICKET_VALUE = 0.5 x average runs-per-wicket in that season & phase
       (a new batter still scores, so a wicket costs about half a partnership)
Both sides are zero-centred: an average player scores 0, positive = better than average.

Output (written back to MySQL for Power BI + saved as CSV):
  player_impact_season : one row per player per season
  player_impact_career : one row per player (career totals + impact per match + role)
"""
import os
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DB_URL = os.getenv("IPL_DB_URL")
if not DB_URL:
    raise RuntimeError("IPL_DB_URL is not set. Copy .env.example to .env and configure your MySQL connection.")
engine = create_engine(DB_URL)
WICKET_WEIGHT = 0.5

# ---------------------------------------------------------------
# 1. Pull ball-by-ball data from MySQL (super overs excluded)
# ---------------------------------------------------------------
d = pd.read_sql("""
    SELECT match_id, season, phase, batter, bowler, batsman_runs, total_runs,
           bowler_runs, is_ball_faced, is_legal_ball, is_wicket, is_bowler_wicket,
           player_dismissed, dismissal_kind
    FROM deliveries
    WHERE is_super_over = 0
""", engine)
print(f"Loaded {len(d):,} deliveries")

# Batter is out on this ball (non-striker run-outs are handled separately below)
d["bat_out"] = ((d["player_dismissed"] == d["batter"])
                & (d["dismissal_kind"] != "retired hurt")).astype(int)
# Any batter dismissal on this ball (striker OR non-striker) - used for the league baseline
d["any_bat_out"] = (d["player_dismissed"].notna()
                    & (d["dismissal_kind"] != "retired hurt")).astype(int)

# ---------------------------------------------------------------
# 2. Baselines: what does an AVERAGE player do in each season x phase?
# ---------------------------------------------------------------
b = (d.groupby(["season", "phase"])
       .agg(bat_runs=("batsman_runs", "sum"), balls_faced=("is_ball_faced", "sum"),
            bowl_runs=("bowler_runs", "sum"), legal=("is_legal_ball", "sum"),
            bowl_wkts=("is_bowler_wicket", "sum"), bat_outs=("any_bat_out", "sum"),
            all_runs=("total_runs", "sum"), all_wkts=("is_wicket", "sum"))
       .reset_index())
b["exp_bat_rpb"] = b.bat_runs / b.balls_faced     # expected batter runs per ball faced
b["exp_bowl_rpb"] = b.bowl_runs / b.legal         # expected runs conceded per legal ball
b["exp_out_rate"] = b.bat_outs / b.balls_faced    # expected dismissals (incl. run-outs at either end) per ball faced
b["exp_wkt_rate"] = b.bowl_wkts / b.legal         # expected bowler wickets per legal ball
b["wicket_value"] = WICKET_WEIGHT * b.all_runs / b.all_wkts

d = d.merge(b[["season", "phase", "exp_bat_rpb", "exp_bowl_rpb",
               "exp_out_rate", "exp_wkt_rate", "wicket_value"]],
            on=["season", "phase"], how="left")

# ---------------------------------------------------------------
# 3. Impact on every ball
# ---------------------------------------------------------------
d["bat_impact"] = ((d.batsman_runs - d.exp_bat_rpb * d.is_ball_faced)
                   - (d.bat_out - d.exp_out_rate * d.is_ball_faced) * d.wicket_value)
d["bowl_impact"] = ((d.exp_bowl_rpb * d.is_legal_ball - d.bowler_runs)
                    + (d.is_bowler_wicket - d.exp_wkt_rate * d.is_legal_ball) * d.wicket_value)

# Non-striker run-outs: batter loses a wicket's value even though he didn't face the ball
ns_out = d[(d.player_dismissed.notna()) & (d.player_dismissed != d.batter)
           & (d.dismissal_kind != "retired hurt")]
ns_pen = (ns_out.assign(pen=-ns_out.wicket_value)
                .groupby(["season", "player_dismissed"])["pen"].sum()
                .rename_axis(["season", "player"]))

# ---------------------------------------------------------------
# 4. Aggregate per player per season
# ---------------------------------------------------------------
bat = (d.groupby(["season", "batter"])
         .agg(runs=("batsman_runs", "sum"), balls_faced=("is_ball_faced", "sum"),
              bat_impact=("bat_impact", "sum"), bat_matches=("match_id", "nunique"))
         .rename_axis(["season", "player"]))
bat["bat_impact"] = bat["bat_impact"].add(ns_pen, fill_value=0).reindex(bat.index)

bowl = (d.groupby(["season", "bowler"])
          .agg(balls_bowled=("is_legal_ball", "sum"), runs_conceded=("bowler_runs", "sum"),
               wickets=("is_bowler_wicket", "sum"), bowl_impact=("bowl_impact", "sum"),
               bowl_matches=("match_id", "nunique"))
          .rename_axis(["season", "player"]))

# Matches played = any match where the player batted OR bowled
mp = (pd.concat([d[["season", "match_id", "batter"]].rename(columns={"batter": "player"}),
                 d[["season", "match_id", "bowler"]].rename(columns={"bowler": "player"})])
        .drop_duplicates().groupby(["season", "player"]).size().rename("matches"))

season = bat.join(bowl, how="outer").join(mp).fillna(0).reset_index()
season["total_impact"] = season.bat_impact + season.bowl_impact
season["impact_per_match"] = season.total_impact / season.matches
season["season_rank"] = season.groupby("season")["total_impact"].rank(ascending=False, method="min")

# ---------------------------------------------------------------
# 5. Career table + role classification
# ---------------------------------------------------------------
sum_cols = ["runs", "balls_faced", "bat_impact", "balls_bowled", "runs_conceded",
            "wickets", "bowl_impact", "total_impact", "matches"]
career = season.groupby("player")[sum_cols].sum()
career["seasons"] = season.groupby("player").size()
career["impact_per_match"] = career.total_impact / career.matches

def role(r):
    bat_share = r.balls_faced / max(r.matches, 1)    # balls faced per match
    bowl_share = r.balls_bowled / max(r.matches, 1)  # balls bowled per match
    if bat_share >= 8 and bowl_share >= 9:
        return "All-rounder"
    return "Bowler" if bowl_share > bat_share else "Batter"

career["role"] = career.apply(role, axis=1)
career = career.reset_index().sort_values("total_impact", ascending=False)
career["career_rank"] = range(1, len(career) + 1)

int_cols = ["runs", "balls_faced", "balls_bowled", "runs_conceded", "wickets", "matches"]
career[int_cols] = career[int_cols].astype(int)
season[int_cols + ["season_rank"]] = season[int_cols + ["season_rank"]].astype(int)
season = season.drop(columns=["bat_matches", "bowl_matches"])
num = career.select_dtypes("float").columns
career[num] = career[num].round(2)
season[season.select_dtypes("float").columns] = season.select_dtypes("float").round(2)

# ---------------------------------------------------------------
# 6. Save: CSV + back to MySQL (Power BI reads these tables)
# ---------------------------------------------------------------
out = ROOT / "data" / "processed"
season.to_csv(out / "player_impact_season.csv", index=False)
career.to_csv(out / "player_impact_career.csv", index=False)
season.to_sql("player_impact_season", engine, if_exists="replace", index=False, chunksize=2000)
career.to_sql("player_impact_career", engine, if_exists="replace", index=False, chunksize=2000)

# ---------------------------------------------------------------
# 7. Show the headline results
# ---------------------------------------------------------------
pd.set_option("display.width", 160)
show = ["player", "role", "matches", "runs", "wickets", "bat_impact", "bowl_impact",
        "total_impact", "impact_per_match"]
print("\nTop 15 players by career impact (runs above average):")
print(career[show].head(15).to_string(index=False))

print("\nTop 10 by impact per match (min 50 matches):")
print(career[career.matches >= 50].nlargest(10, "impact_per_match")[show].to_string(index=False))

print("\nMost valuable player each season:")
mvp = season[season.season_rank == 1][["season", "player", "runs", "wickets", "total_impact"]]
print(mvp.to_string(index=False))

# Sanity check: impact should be roughly zero-sum across the league
print(f"\nLeague-wide sum of bat impact: {season.bat_impact.sum():.0f} "
      f"| bowl impact: {season.bowl_impact.sum():.0f}  (both should be near 0)")
