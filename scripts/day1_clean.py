"""
IPL Analytics Project - Day 1: Data Cleaning & Feature Engineering
Input : data/raw/matches.csv, data/raw/deliveries.csv
Output: data/processed/matches_clean.csv, data/processed/deliveries_clean.csv
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

matches = pd.read_csv(RAW / "matches.csv")
deliveries = pd.read_csv(RAW / "deliveries.csv")

# ---------------------------------------------------------------
# 1. SEASON: "2007/08" is really IPL 2008, "2009/10" is 2010, "2020/21" is 2020
# ---------------------------------------------------------------
season_map = {"2007/08": 2008, "2009/10": 2010, "2020/21": 2020}
matches["season"] = matches["season"].replace(season_map).astype(int)
matches["date"] = pd.to_datetime(matches["date"])

# ---------------------------------------------------------------
# 2. TEAMS: same franchise under different names -> one current name
# ---------------------------------------------------------------
team_map = {
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
}
team_cols_m = ["team1", "team2", "toss_winner", "winner"]
matches[team_cols_m] = matches[team_cols_m].replace(team_map)
deliveries[["batting_team", "bowling_team"]] = deliveries[["batting_team", "bowling_team"]].replace(team_map)

# ---------------------------------------------------------------
# 3. VENUES: "Wankhede Stadium" vs "Wankhede Stadium, Mumbai" etc.
#    Strip the city suffix, then fix known aliases.
# ---------------------------------------------------------------
venue_map = {
    "M.Chinnaswamy Stadium": "M Chinnaswamy Stadium",
    "Feroz Shah Kotla": "Arun Jaitley Stadium",
    "Punjab Cricket Association Stadium": "Punjab Cricket Association IS Bindra Stadium",
    "Sardar Patel Stadium": "Narendra Modi Stadium",
    "Zayed Cricket Stadium": "Sheikh Zayed Stadium",
}
matches["venue"] = (matches["venue"].str.split(",").str[0].str.strip()
                    .replace(venue_map))

# City is missing for 51 matches (mostly UAE) - fill from venue
venue_city = (matches.dropna(subset=["city"]).groupby("venue")["city"]
              .agg(lambda s: s.mode()[0]))
venue_city.update({"Dubai International Cricket Stadium": "Dubai",
                   "Sharjah Cricket Stadium": "Sharjah"})
matches["city"] = matches["city"].fillna(matches["venue"].map(venue_city))
matches["city"] = matches["city"].replace({"Bangalore": "Bengaluru"})

# ---------------------------------------------------------------
# 4. MATCH TYPE: old playoff names -> modern equivalents + playoff flag
# ---------------------------------------------------------------
matches["match_type"] = matches["match_type"].replace(
    {"Semi Final": "Qualifier", "Elimination Final": "Eliminator"})
matches["is_playoff"] = (matches["match_type"] != "League").astype(int)

# ---------------------------------------------------------------
# 5. Derived match features
# ---------------------------------------------------------------
matches["toss_winner_won"] = (matches["toss_winner"] == matches["winner"]).astype(int)
matches["batting_first"] = np.where(matches["toss_decision"] == "bat",
                                    matches["toss_winner"],
                                    np.where(matches["toss_winner"] == matches["team1"],
                                             matches["team2"], matches["team1"]))
matches["bat_first_won"] = (matches["batting_first"] == matches["winner"]).astype(int)
matches["has_result"] = (~matches["result"].isin(["no result"])).astype(int)
# Era tag - useful for "how has the game changed" analysis
matches["era"] = pd.cut(matches["season"], bins=[2007, 2012, 2017, 2022, 2030],
                        labels=["2008-12", "2013-17", "2018-22", "2023+ (Impact Player)"])

# ---------------------------------------------------------------
# 6. DELIVERIES: correct cricket logic
# ---------------------------------------------------------------
deliveries = deliveries.replace("NA", np.nan)
deliveries["over"] = deliveries["over"] + 1          # 0-indexed -> real over number
deliveries["phase"] = pd.cut(deliveries["over"], bins=[0, 6, 15, 20],
                             labels=["Powerplay", "Middle", "Death"])
# Wides & no-balls are NOT legal deliveries (don't count as balls faced/bowled)
deliveries["is_legal_ball"] = (~deliveries["extras_type"].isin(["wides", "noballs"])).astype(int)
# Batter faces every ball except wides
deliveries["is_ball_faced"] = (deliveries["extras_type"] != "wides").astype(int)
deliveries["is_four"] = (deliveries["batsman_runs"] == 4).astype(int)
deliveries["is_six"] = (deliveries["batsman_runs"] == 6).astype(int)
deliveries["is_dot"] = (deliveries["total_runs"] == 0).astype(int)
# Bowler only gets credit for these dismissals
bowler_wkts = ["caught", "bowled", "lbw", "caught and bowled", "stumped", "hit wicket"]
deliveries["is_bowler_wicket"] = deliveries["dismissal_kind"].isin(bowler_wkts).astype(int)
# Runs conceded by bowler exclude byes / leg-byes / penalty
deliveries["bowler_runs"] = deliveries["total_runs"] - np.where(
    deliveries["extras_type"].isin(["byes", "legbyes", "penalty"]), deliveries["extra_runs"], 0)

# Attach season & venue to every ball (handy for every later analysis)
deliveries = deliveries.merge(matches[["id", "season", "venue", "era"]],
                              left_on="match_id", right_on="id", how="left").drop(columns="id")

# Super-over innings (3+) are a different game - flag them, exclude by default
deliveries["is_super_over"] = (deliveries["inning"] > 2).astype(int)

# ---------------------------------------------------------------
# 7. Sanity checks - a project that validates its data looks professional
# ---------------------------------------------------------------
assert matches["id"].is_unique
assert deliveries["match_id"].isin(matches["id"]).all()
assert matches["season"].between(2008, 2024).all()
print("Seasons:", matches["season"].nunique(), "| Teams:", matches["team1"].nunique(),
      "| Venues:", matches["venue"].nunique(), "| Missing city:", matches["city"].isna().sum())

matches.to_csv(OUT / "matches_clean.csv", index=False)
deliveries.to_csv(OUT / "deliveries_clean.csv", index=False)
print("Saved:", len(matches), "matches,", len(deliveries), "deliveries")
