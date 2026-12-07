# IPL Match Analytics (2008–2024)

An end-to-end IPL analytics project using **Python, Pandas, MySQL, machine learning and Power BI** to study team performance, venue trends, player contribution and match momentum across 17 IPL seasons.

**Author:** [Suranjan](https://github.com/Suranjan1504)  
**Coverage:** IPL 2008–2024  
**Tools:** Python · Pandas · MySQL 8 · scikit-learn · Power BI

## Project at a glance

| Metric | Value |
|---|---:|
| Seasons | 17 |
| Matches | 1,095 |
| Ball-by-ball deliveries | 260,920 |
| Cleaned venues | 37 |
| Players in career impact output | 732 |
| Player-season records | 2,937 |
| Power BI report pages | 5 |

## Questions explored

- How have team results, toss decisions and venue patterns varied across seasons?
- Which teams perform better when chasing, and how does this vary by venue?
- How can player contributions be compared across seasons and match phases?
- Which players create the largest impact relative to season-and-phase baselines?
- How does the chasing team's win probability change after each delivery?

## Power BI dashboard

Open [`powerbi/IPL_Analytics.pbix`](powerbi/IPL_Analytics.pbix) with Power BI Desktop. The report contains five pages:

1. **Overview** — high-level IPL trends and summary indicators.
2. **Season Story** — season-wise performance and scoring trends.
3. **Teams, Venue & Toss** — team outcomes, venue chasing/defending patterns and toss analysis.
4. **Player Impact** — player contribution and impact comparisons.
5. **Match Replay** — ball-by-ball win-probability movement and key match swings.

The repository currently includes analysis charts under `reports/`. Final exported screenshots of all five Power BI pages can be added under `docs/` after exporting them from Power BI Desktop.

## Technical workflow

```text
Raw match and delivery CSVs
          |
          v
Python / Pandas cleaning and feature engineering
          |
          v
MySQL relational tables
          |
          +--------------------------+
          |                          |
          v                          v
SQL match/player analysis     Python ML pipelines
          |                          |
          |                   +------+------+
          |                   |             |
          |              Player Impact  Win Probability
          |                 Index           + WPA
          |                   |             |
          +-------------------+-------------+
                              |
                              v
                         Power BI report
```

### 1. Data cleaning

`scripts/day1_clean.py` standardizes historical season labels, franchise names and venue aliases, derives match-level fields, labels innings phases, creates delivery indicators and exports cleaned data.

### 2. MySQL analytics

The `sql/` directory contains four MySQL scripts:

| File | Purpose |
|---|---|
| `01_schema_mysql.sql` | Creates the match and delivery tables and indexes. |
| `02_match_analysis_mysql.sql` | Match, team, toss and venue analysis. |
| `03_player_analysis.sql` | Player and performance analysis. |
| `04_powerbi_model.sql` | Prepares analytical tables for Power BI. |

**Caution:** the schema script contains `DROP TABLE IF EXISTS`. Run it only against a new/empty project database or after backing up existing tables.

### 3. Player Impact Index

`scripts/day3_player_impact.py` calculates a custom, zero-centred impact measure using runs above season-and-phase averages. Batting and bowling are evaluated against baselines for Powerplay, Middle and Death phases, with a wicket-value adjustment.

Outputs include player-season and career impact tables. This is a **project-defined analytical metric**, not an official IPL statistic.

### 4. Win probability and Win Probability Added

`scripts/day4_win_probability.py` estimates the chasing team's win probability after each delivery using match-state features including required run rate, wickets remaining, balls remaining and fraction of target remaining.

The pipeline compares a required-run-rate baseline, Logistic Regression and Gradient Boosting. It uses 2008–2021 for training and 2022–2024 for evaluation, then selects the model with the lowest evaluation log loss and refits it on eligible chase states.

Win Probability Added (WPA) is the change in estimated win probability from one delivery to the next.

#### Model comparison

| Model | Log loss ↓ | Brier score ↓ | ROC AUC ↑ | Accuracy |
|---|---:|---:|---:|---:|
| **Logistic Regression** | **0.4319** | **0.1413** | **0.8819** | **0.7952** |
| Gradient Boosting | 0.4443 | 0.1441 | 0.8792 | 0.7906 |
| Required run rate baseline | 0.4970 | 0.1619 | 0.8438 | 0.7642 |

These are delivery-state metrics on 2022–2024 evaluation seasons. The same evaluation period is used for model-family selection, so treat the metrics as comparative project results rather than an untouched final benchmark.

## Repository structure

```text
data/
  raw/                 # Original IPL match and delivery CSVs
  processed/           # Cleaned and derived analytical datasets
models/                # Serialized win-probability model
powerbi/               # Power BI report
reports/               # Model evaluation charts
scripts/               # Python data and modelling pipeline
sql/                   # MySQL schema and analysis queries
docs/                  # Dashboard documentation and screenshots
```

## Reproducing the project

### Requirements

- Python 3.13+
- MySQL 8+
- Power BI Desktop

Install the Python dependencies:

```bash
python -m venv .venv
# Activate the environment, then:
pip install -r requirements.txt
```

Create a MySQL database:

```sql
CREATE DATABASE ipl CHARACTER SET utf8mb4;
```

Run the schema against the new database:

```bash
mysql -u <your_mysql_user> -p ipl < sql/01_schema_mysql.sql
```

Copy `.env.example` to `.env`, then set your local database URL in `IPL_DB_URL`. Never commit the real `.env` file.

Run the pipeline from the repository root:

```bash
python scripts/day1_clean.py
python scripts/load_to_mysql.py
python scripts/day3_player_impact.py
python scripts/day4_win_probability.py
```

Run the remaining SQL analysis files in MySQL Workbench or another MySQL client. Open the PBIX report in Power BI Desktop and configure your local MySQL data source before refreshing.

## Dataset and attribution

The source files correspond to the [IPL Complete Dataset (2008–2024) on Kaggle](https://www.kaggle.com/datasets/patrickb1912/ipl-complete-dataset-20082020), which acknowledges [Cricsheet](https://cricsheet.org/) as the underlying data source. Please retain attribution and review the current dataset license/terms before redistributing the raw or processed data.

## Limitations

- Historical franchise names are consolidated to current franchise names for longitudinal comparisons.
- The Player Impact Index is a custom metric and should be interpreted alongside underlying batting and bowling statistics.
- The win-probability model is designed for second-innings chases in eligible full-length matches; no-results, ties and rain/DLS-affected matches are excluded.
- Evaluation metrics are calculated on delivery-level match states, not one row per match.

## Security

- Keep database passwords, tokens and private connection strings out of source control.
- Configure database credentials through a local `.env` file.
- The supplied virtual environment is intentionally excluded; recreate it from `requirements.txt`.
