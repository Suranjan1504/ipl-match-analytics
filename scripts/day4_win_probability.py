"""
IPL Analytics - Day 4: Ball-by-ball Win Probability Model (2nd innings / chases)
-------------------------------------------------------------------------------
Question: at any moment in a chase, what is the chasing team's chance of winning?

Design decisions (be ready to explain these in interviews):
  * TIME-BASED SPLIT: train on 2008-2021, test on 2022-2024. A random split would
    leak balls from the same match into train and test, and would hide the fact
    that the game changed in the Impact Player era.
  * Unit of prediction = the match STATE after each ball (runs left, balls left,
    wickets left, required rate, ...). Label = did the chasing team win?
  * Excluded: no-results, ties (decided by super over), rain-reduced (DLS) games.
  * Model choice by evidence: we compare a 1-feature baseline, Logistic Regression
    and Gradient Boosting on the test seasons and keep the best one.
  * Win Probability Added (WPA): the change in win probability on each ball is
    credited to the batter (+) and the bowler (-). This measures CLUTCH impact.

Outputs:
  MySQL tables : win_prob_ball (every chase ball), player_wpa (per player-season)
  CSV          : data/processed/model_metrics.csv, calibration.csv
  Charts       : reports/calibration.png, reports/example_match.png (most dramatic chase since 2023)
  Model file   : models/win_prob_model.joblib
"""
import os
from pathlib import Path
from dotenv import load_dotenv
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sqlalchemy import create_engine
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DB_URL = os.getenv("IPL_DB_URL")
if not DB_URL:
    raise RuntimeError("IPL_DB_URL is not set. Copy .env.example to .env and configure your MySQL connection.")
engine = create_engine(DB_URL)
for folder in ["reports", "models"]:
    (ROOT / folder).mkdir(exist_ok=True)

# ---------------------------------------------------------------
# 1. Load chases (2nd innings) of complete, normal 20-over matches
# ---------------------------------------------------------------
matches = pd.read_sql("""
    SELECT match_id, season, match_date, team1, team2, winner, target_runs, match_type, venue
    FROM matches
    WHERE has_result = 1 AND result <> 'tie' AND method IS NULL AND target_overs = 20
""", engine)

balls = pd.read_sql("""
    SELECT delivery_id, match_id, over_no, ball, batting_team, bowling_team,
           batter, bowler, total_runs, is_wicket, is_legal_ball
    FROM deliveries
    WHERE inning = 2
    ORDER BY match_id, delivery_id
""", engine)

d = balls.merge(matches, on="match_id", how="inner")
print(f"{d.match_id.nunique()} chases, {len(d):,} balls")

# ---------------------------------------------------------------
# 2. Build the match state AFTER each ball
# ---------------------------------------------------------------
g = d.groupby("match_id")
d["ball_seq"] = g.cumcount() + 1
d["target"] = d["target_runs"]
d["runs_left"] = d["target"] - g["total_runs"].cumsum()
d["balls_left"] = 120 - g["is_legal_ball"].cumsum()
d["wickets_left"] = 10 - g["is_wicket"].cumsum()
d["chase_won"] = (d["batting_team"] == d["winner"]).astype(int)

def add_features(x):
    x = x.copy()
    x["rrr"] = (6 * x["runs_left"] / x["balls_left"].clip(lower=1)).clip(-10, 36)
    x["frac_runs_left"] = x["runs_left"] / x["target"]                       # how much of the target is left
    x["runs_per_wicket"] = x["runs_left"] / x["wickets_left"].clip(lower=1)  # runs each remaining wicket must cover
    return x

d = add_features(d)
FEATURES = ["rrr", "wickets_left", "balls_left", "frac_runs_left", "runs_per_wicket"]

# Terminal states (chase already won or lost) have a known answer - not used for training
live = d[(d.runs_left > 0) & (d.balls_left > 0) & (d.wickets_left > 0)]
train, test = live[live.season <= 2021], live[live.season >= 2022]
print(f"Train: {train.match_id.nunique()} matches ({len(train):,} states) | "
      f"Test: {test.match_id.nunique()} matches ({len(test):,} states)")

# ---------------------------------------------------------------
# 3. Compare models on the unseen 2022-24 seasons
# ---------------------------------------------------------------
candidates = {
    "Baseline (required run rate only)": (["rrr"], LogisticRegression(max_iter=2000)),
    "Logistic Regression": (FEATURES, make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000))),
    "Gradient Boosting": (FEATURES, HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.05, max_depth=4, min_samples_leaf=200, random_state=42)),
}
rows = []
for name, (feats, model) in candidates.items():
    model.fit(train[feats], train.chase_won)
    p = model.predict_proba(test[feats])[:, 1]
    rows.append({"model": name,
                 "log_loss": log_loss(test.chase_won, p),
                 "brier": brier_score_loss(test.chase_won, p),
                 "roc_auc": roc_auc_score(test.chase_won, p),
                 "accuracy": accuracy_score(test.chase_won, p > 0.5)})
metrics = pd.DataFrame(rows).round(4).sort_values("log_loss")
print("\nTest-set performance (2022-2024, lower log loss / brier = better):")
print(metrics.to_string(index=False))
metrics.to_csv(ROOT / "data" / "processed" / "model_metrics.csv", index=False)

best_name = metrics.iloc[0]["model"]
best_feats, best_model = candidates[best_name]
print(f"\nSelected model: {best_name}")

# Accuracy by stage of the chase - the model should get sharper as the chase goes on
p_test = best_model.predict_proba(test[best_feats])[:, 1]
stage = pd.cut(120 - test.balls_left, [0, 36, 90, 120], labels=["Overs 1-6", "Overs 7-15", "Overs 16-20"])
print("\nAccuracy by stage of chase:")
print((pd.Series((p_test > 0.5) == test.chase_won.values).groupby(stage.values, observed=True)
         .mean().round(3)).to_string())

# Calibration: when the model says 70%, does the team win ~70% of the time?
calib = (pd.DataFrame({"pred": p_test, "won": test.chase_won.values})
           .assign(bin=lambda x: pd.cut(x.pred, np.linspace(0, 1, 11)))
           .groupby("bin", observed=True)
           .agg(predicted=("pred", "mean"), actual=("won", "mean"), states=("won", "size"))
           .reset_index(drop=True).round(3))
calib.to_csv(ROOT / "data" / "processed" / "calibration.csv", index=False)
print("\nCalibration (predicted vs actual win rate):")
print(calib.to_string(index=False))

# ---------------------------------------------------------------
# 4. Refit the chosen model on ALL seasons, predict every chase ball
# ---------------------------------------------------------------
best_model.fit(live[best_feats], live.chase_won)
joblib.dump({"model": best_model, "features": best_feats}, ROOT / "models" / "win_prob_model.joblib")

d["win_prob"] = best_model.predict_proba(d[best_feats])[:, 1]
d.loc[d.runs_left <= 0, "win_prob"] = 1.0                                           # target reached
d.loc[(d.runs_left > 0) & ((d.balls_left <= 0) | (d.wickets_left <= 0)), "win_prob"] = 0.0  # chase failed

# Probability BEFORE each ball = after previous ball (or start-of-chase state for ball 1)
start = add_features(matches.assign(runs_left=matches.target_runs, balls_left=120,
                                    wickets_left=10, target=matches.target_runs))
start["p_start"] = best_model.predict_proba(start[best_feats])[:, 1]
d = d.merge(start[["match_id", "p_start"]], on="match_id", how="left")
d["win_prob_before"] = d.groupby("match_id")["win_prob"].shift(1).fillna(d["p_start"])
d["wpa"] = d["win_prob"] - d["win_prob_before"]     # swing caused by this ball (chasing team's view)

# ---------------------------------------------------------------
# 5. Win Probability Added per player: who changes matches?
# ---------------------------------------------------------------
bat_wpa = d.groupby(["season", "batter"])["wpa"].sum().rename("bat_wpa")
bowl_wpa = (-d.groupby(["season", "bowler"])["wpa"].sum()).rename("bowl_wpa")
bat_wpa.index.names = bowl_wpa.index.names = ["season", "player"]
player_wpa = pd.concat([bat_wpa, bowl_wpa], axis=1).fillna(0)
player_wpa["total_wpa"] = player_wpa.bat_wpa + player_wpa.bowl_wpa
player_wpa = player_wpa.round(3).reset_index()

career_wpa = player_wpa.groupby("player")[["bat_wpa", "bowl_wpa", "total_wpa"]].sum().round(2)
print("\nClutch leaderboard - career Win Probability Added in chases (1.0 = one whole win):")
print(career_wpa.nlargest(10, "total_wpa").to_string())

print("\nBiggest single-ball swings in IPL chases:")
swing_cols = ["season", "batting_team", "bowling_team", "over_no", "ball", "batter",
              "bowler", "total_runs", "is_wicket", "win_prob_before", "win_prob", "wpa"]
print(d.reindex(d.wpa.abs().sort_values(ascending=False).index)[swing_cols]
       .head(8).round(3).to_string(index=False))

# ---------------------------------------------------------------
# 6. Save to MySQL for Power BI
# ---------------------------------------------------------------
out_cols = ["delivery_id", "match_id", "season", "ball_seq", "over_no", "ball", "batting_team",
            "bowling_team", "batter", "bowler", "total_runs", "is_wicket", "target", "runs_left",
            "balls_left", "wickets_left", "rrr", "win_prob_before", "win_prob", "wpa", "chase_won"]
win_prob_ball = d[out_cols].round(4)
win_prob_ball.to_sql("win_prob_ball", engine, if_exists="replace", index=False, chunksize=5000)
player_wpa.to_sql("player_wpa", engine, if_exists="replace", index=False, chunksize=2000)
print(f"\nSaved win_prob_ball ({len(win_prob_ball):,} rows) and player_wpa ({len(player_wpa):,} rows) to MySQL")

# ---------------------------------------------------------------
# 7. Charts for the README
# ---------------------------------------------------------------
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
BLUE, ORANGE = "#2a78d6", "#eb6834"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.facecolor": SURFACE,
                     "figure.facecolor": SURFACE, "axes.spines.top": False, "axes.spines.right": False})

# 7a. Calibration chart
fig, ax = plt.subplots(figsize=(6, 5.2))
ax.plot([0, 1], [0, 1], color=INK2, lw=1, ls="--", label="Perfect calibration")
ax.plot(calib.predicted, calib.actual, color=BLUE, lw=2, marker="o", ms=8,
        markeredgecolor=SURFACE, markeredgewidth=2, label=best_name)
ax.set(xlim=(0, 1), ylim=(0, 1), xlabel="Predicted win probability", ylabel="Actual win rate")
ax.grid(color=GRID, lw=0.8); ax.set_axisbelow(True)
ax.set_title("Model calibration on unseen 2022–2024 chases", loc="left", color=INK, fontsize=12)
ax.legend(frameon=False, labelcolor=INK2, loc="upper left")
fig.tight_layout(); fig.savefig(ROOT / "reports" / "calibration.png", dpi=150); plt.close(fig)

# 7b. Example: the most dramatic chase since 2023 (largest single-ball swing)
mid = d.loc[d[d.season >= 2023].wpa.abs().idxmax(), "match_id"]
m = d[d.match_id == mid].copy()
m["over_float"] = (120 - m.balls_left) / 6
first = pd.DataFrame({"over_float": [0], "win_prob": [m.p_start.iloc[0]], "is_wicket": [0]})
line = pd.concat([first, m[["over_float", "win_prob", "is_wicket"]]], ignore_index=True)
ABBR = {"Chennai Super Kings": "CSK", "Mumbai Indians": "MI", "Kolkata Knight Riders": "KKR",
        "Royal Challengers Bengaluru": "RCB", "Sunrisers Hyderabad": "SRH", "Rajasthan Royals": "RR",
        "Delhi Capitals": "DC", "Punjab Kings": "PBKS", "Gujarat Titans": "GT", "Lucknow Super Giants": "LSG"}
chase_team = ABBR.get(m.batting_team.iloc[0], m.batting_team.iloc[0])
bowl_team = ABBR.get(m.bowling_team.iloc[0], m.bowling_team.iloc[0])
fig, ax = plt.subplots(figsize=(9, 4.8))
ax.plot(line.over_float, 100 * line.win_prob, color=BLUE, lw=2)
ax.plot(line.over_float, 100 * (1 - line.win_prob), color=ORANGE, lw=2)
ax.axhline(50, color=GRID, lw=1)
wk = line[line.is_wicket == 1]
ax.plot(wk.over_float, 100 * wk.win_prob, "o", color=BLUE, ms=8, markeredgecolor=SURFACE, markeredgewidth=2)
end_x = line.over_float.iloc[-1]
ax.text(end_x + 0.2, 100 * line.win_prob.iloc[-1] - 4, chase_team + " (chasing)", color=INK, va="center", fontsize=9)
ax.text(end_x + 0.2, 100 * (1 - line.win_prob.iloc[-1]) + 4, bowl_team, color=INK, va="center", fontsize=9)
ax.set(xlim=(0, 20), ylim=(-2, 102), xlabel="Overs into the chase", ylabel="Win probability (%)")
ax.set_xticks(range(0, 21, 2)); ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
date = m.match_date.iloc[0]
ax.set_title(f"{chase_team} vs {bowl_team}, {pd.to_datetime(date):%d %b %Y}: "
             f"win probability through the chase (dots = wickets)", loc="left", color=INK, fontsize=11)
fig.tight_layout(); fig.subplots_adjust(right=0.86)
fig.savefig(ROOT / "reports" / "example_match.png", dpi=150); plt.close(fig)
print("Charts saved to reports/")
