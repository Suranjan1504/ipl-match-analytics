# IPL Match Analytics (2008–2024)

An end-to-end IPL analytics project using **Python, Pandas, MySQL, machine learning and Power BI** to study team performance, venue trends, player contribution and match momentum across 17 IPL seasons.

**Author:** [Suranjan](https://github.com/Suranjan1504)  
**Coverage:** IPL 2008–2024  
**Tools:** Python · Pandas · MySQL 8 · scikit-learn · Power BI

> **Repository status:** Python and SQL source code, setup files and documentation are committed. The original ZIP also contains the PBIX report, data files, charts and serialized model; those binary/data assets still need to be added from the local project folder before this repository represents the complete project release.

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

## Dashboard

The intended five-page Power BI report is:

1. **Overview** — high-level IPL trends and summary indicators.
2. **Season Story** — season-wise performance and scoring trends.
3. **Teams, Venue & Toss** — team outcomes, venue chasing/defending patterns and toss analysis.
4. **Player Impact** — player contribution and impact comparisons.
5. **Match Replay** — ball-by-ball win-probability movement and key match swings.

The project ZIP includes the Power BI report as `Final_Project.pbix`. For the repository release, place the final formatted report at `powerbi/IPL_Analytics.pbix`. Export and add the five final page screenshots under `docs/` after checking the report in Power BI Desktop. Generated model-analysis charts are separate from report-page screenshots.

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

### 1. Data cleaning and feature engineering

`scripts/day1_clean.py` standardizes season labels, franchise names and venue aliases; derives match-level fields; labels innings phases; creates delivery indicators; flags Super Over deliveries; and exports cleaned CSVs.

### 2. MySQL analytics

The `sql/` directory contains four MySQL 8 scripts:

| File | Purpose |
|---|---|
| `01_schema_mysql.sql` | Creates the match and delivery tables and indexes. |
| `02_match_analysis_mysql.sql` | Match, team, toss and venue analysis. |
| `03_player_analysis.sql` | Player and performance analysis. |
| `04_powerbi_model.sql` | Builds fact and dimension views for Power BI. |

**Caution:** `01_schema_mysql.sql` contains `DROP TABLE IF EXISTS`. Run it only against a new/empty project database or after backing up existing tables.

### 3. Player Impact Index

`scripts/day3_player_impact.py` calculates a custom, zero-centred impact measure using runs above season-and-phase averages. Batting and bowling are evaluated against baselines for Powerplay, Middle and Death phases, with a wicket-value adjustment.

Outputs include player-season and career impact tables. This is a **project-defined analytical metric**, not an official IPL statistic.

### 4. Win probability and Win Probability Added

`scripts/day4_win_probability.py` estimates the chasing team's win probability after each delivery using match-state features such as required run rate, wickets remaining, balls remaining and fraction of target remaining.

The pipeline compares a required-run-rate baseline, Logistic Regression and Gradient Boosting. It uses 2008–2021 for training and 2022–2024 for evaluation, then selects the model with the lowest evaluation log loss and refits it on eligible chase states.

Win Probability Added (WPA) is the change in estimated win probability from one delivery to the next.

#### Model comparison

| Model | Log loss ↓ | Brier score ↓ | ROC AUC ↑ | Accuracy |
|---|---:|---:|---:|---:|
| **Logistic Regression** | **0.4319** | **0.1413** | **0.8819** | **0.7952** |
| Gradient Boosting | 0.4443 | 0.1441 | 0.8792 | 0.7906 |
| Required run rate baseline | 0.4970 | 0.1619 | 0.8438 | 0.7642 |

These are delivery-state metrics on the 2022–2024 evaluation seasons. The same evaluation period is used for model-family selection, so treat the results as comparative project metrics rather than an untouched final benchmark.

## Repository structure

```text
ipl-match-analytics/
├── scripts/             # Python cleaning, loading, player impact and win-probability code
├── sql/                 # MySQL schema, match/player analysis and Power BI views
├── docs/                # Instructions for final Power BI page screenshots
├── data/                # Add raw and processed CSV assets from the project ZIP
├── models/              # Add the serialized model artifact from the project ZIP
├── powerbi/             # Add final report as IPL_Analytics.pbix
├── reports/             # Add generated model evaluation charts
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup and reproduction

### Requirements

- Python 3.13+ (the supplied model artifact was serialized with scikit-learn 1.9.1).
- MySQL 8.0+.
- Power BI Desktop to open and refresh the report.

Install dependencies:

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

The input files expected by the cleaning script are `data/raw/matches.csv` and `data/raw/deliveries.csv`. Obtain them from the dataset linked below and place them in that folder. The cleaning script writes outputs under `data/processed/`.

Copy `.env.example` to `.env` and configure your own local MySQL connection in `IPL_DB_URL`. Never commit the real `.env` file.

Run the pipeline from the repository root:

```bash
python scripts/day1_clean.py
python scripts/load_to_mysql.py
python scripts/day3_player_impact.py
python scripts/day4_win_probability.py
```

Run the remaining SQL analysis files in MySQL Workbench or another MySQL client. Run `04_powerbi_model.sql` after the derived tables have been created. Open the PBIX report in Power BI Desktop and configure your local MySQL data source before refreshing.

## Dataset and attribution

The source files correspond to the [IPL Complete Dataset (2008–2024) on Kaggle](https://www.kaggle.com/datasets/patrickb1912/ipl-complete-dataset-20082020), which acknowledges [Cricsheet](https://cricsheet.org/) as the underlying data source. Retain attribution and review the dataset's current license/terms before redistributing raw or processed data.

## Security

- Keep database passwords, tokens and private connection strings out of source control.
- Configure database credentials through a local `.env` file.
- The provided virtual environment is intentionally excluded; recreate it using `requirements.txt`.

## Limitations

- Historical franchise names are consolidated to current franchise names for longitudinal comparisons.
- The Player Impact Index is a custom metric and should be interpreted alongside the underlying batting and bowling statistics.
- The win-probability model is designed for second-innings chases in eligible full-length matches; no-results, ties and rain/DLS-affected matches are excluded.
- Evaluation metrics are calculated on delivery-level match states, not one row per match.

## Author

**Suranjan** · [GitHub Profile](https://github.com/Suranjan1504)
