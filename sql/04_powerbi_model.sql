-- =============================================================
-- IPL Analytics | 04_powerbi_model.sql   (MySQL 8.0+)
-- Day 4: A STAR SCHEMA for Power BI.
-- Power BI imports these views - not the raw tables.
--   Dimensions (filters):  dim_season, dim_team, dim_venue, dim_player, dim_match
--   Facts (numbers):       fact_team_match, fact_phase, fact_batting, fact_bowling,
--                          player_impact_season, player_wpa, win_prob_ball
-- Run AFTER day3_player_impact.py and day4_win_probability.py
-- =============================================================
USE ipl;

-- -------------------------------------------------------------
-- FACT: one row per TEAM per MATCH.
-- Why: matches has team1/team2 in two columns, so "wins by team" needs
-- UNIONs every time. Unpivoting once makes every team measure a simple SUM.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW fact_team_match AS
WITH inn AS (
    SELECT match_id, batting_team,
           SUM(total_runs) AS runs, SUM(is_wicket) AS wkts,
           SUM(is_four) AS fours, SUM(is_six) AS sixes
    FROM deliveries
    WHERE is_super_over = 0
    GROUP BY match_id, batting_team
),
tm AS (
    SELECT match_id, team1 AS team, team2 AS opponent FROM matches
    UNION ALL
    SELECT match_id, team2, team1 FROM matches
)
SELECT  m.match_id, m.season, m.match_date, m.venue, m.match_type, m.is_playoff,
        tm.team, tm.opponent,
        CASE WHEN m.toss_winner = tm.team THEN 1 ELSE 0 END    AS won_toss,
        m.toss_decision,
        CASE WHEN m.batting_first = tm.team THEN 1 ELSE 0 END  AS batted_first,
        m.has_result,
        CASE WHEN m.has_result = 0 THEN NULL
             WHEN m.winner = tm.team THEN 1 ELSE 0 END          AS won,
        m.result, m.result_margin,
        bat.runs  AS runs_scored,  bat.wkts AS wickets_lost,
        bat.fours, bat.sixes,
        bowl.runs AS runs_conceded, bowl.wkts AS wickets_taken
FROM matches m
JOIN tm        ON tm.match_id = m.match_id
LEFT JOIN inn bat  ON bat.match_id  = m.match_id AND bat.batting_team  = tm.team
LEFT JOIN inn bowl ON bowl.match_id = m.match_id AND bowl.batting_team = tm.opponent;


-- FACT: phase summary (small table instead of importing 260k balls)
CREATE OR REPLACE VIEW fact_phase AS
SELECT  season, venue, batting_team AS team, phase,
        SUM(total_runs)      AS runs,
        SUM(is_legal_ball)   AS legal_balls,
        SUM(is_wicket)       AS wickets,
        SUM(is_dot)          AS dots,
        COUNT(*)             AS deliveries,
        SUM(is_four)         AS fours,
        SUM(is_six)          AS sixes
FROM deliveries
WHERE is_super_over = 0
GROUP BY season, venue, batting_team, phase;


-- FACTS: batting / bowling innings (reuse the Day 3 views, renamed for the model)
CREATE OR REPLACE VIEW fact_batting AS
SELECT match_id, season, batting_team AS team, batter AS player,
       runs, balls, fours, sixes, dots, is_out
FROM vw_batter_innings;

CREATE OR REPLACE VIEW fact_bowling AS
SELECT match_id, season, bowling_team AS team, bowler AS player,
       balls, runs_conceded, wickets, dots, boundaries_conceded
FROM vw_bowler_innings;


-- -------------------------------------------------------------
-- DIMENSIONS
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW dim_season AS
SELECT  m.season,
        MAX(m.era)                                              AS era,
        COUNT(*)                                                AS matches,
        MAX(CASE WHEN m.match_type = 'Final' THEN m.winner END) AS champion
FROM matches m
GROUP BY m.season;

CREATE OR REPLACE VIEW dim_team AS
SELECT  t.team,
        CASE t.team
            WHEN 'Chennai Super Kings'         THEN 'CSK'
            WHEN 'Mumbai Indians'              THEN 'MI'
            WHEN 'Kolkata Knight Riders'       THEN 'KKR'
            WHEN 'Royal Challengers Bengaluru' THEN 'RCB'
            WHEN 'Sunrisers Hyderabad'         THEN 'SRH'
            WHEN 'Rajasthan Royals'            THEN 'RR'
            WHEN 'Delhi Capitals'              THEN 'DC'
            WHEN 'Punjab Kings'                THEN 'PBKS'
            WHEN 'Gujarat Titans'              THEN 'GT'
            WHEN 'Lucknow Super Giants'        THEN 'LSG'
            WHEN 'Deccan Chargers'             THEN 'DCG'
            WHEN 'Rising Pune Supergiant'      THEN 'RPS'
            WHEN 'Gujarat Lions'               THEN 'GL'
            WHEN 'Pune Warriors'               THEN 'PWI'
            WHEN 'Kochi Tuskers Kerala'        THEN 'KTK'
        END AS team_code,
        CASE WHEN MAX(t.season) = 2024 THEN 'Active' ELSE 'Defunct' END AS status
FROM (SELECT team1 AS team, season FROM matches
      UNION ALL SELECT team2, season FROM matches) t
GROUP BY t.team;

CREATE OR REPLACE VIEW dim_venue AS
SELECT  venue, MAX(city) AS city, COUNT(*) AS matches_hosted,
        CASE WHEN MAX(city) IN ('Dubai','Sharjah','Abu Dhabi') THEN 'UAE'
             WHEN MAX(city) IN ('Cape Town','Port Elizabeth','Durban','Centurion','Johannesburg',
                                'Kimberley','East London','Bloemfontein') THEN 'South Africa'
             ELSE 'India' END AS country
FROM matches
GROUP BY venue;

-- dim_player comes from the Day 3 impact table (every player who batted or bowled)
CREATE OR REPLACE VIEW dim_player AS
SELECT player, role, matches AS career_matches, seasons, career_rank
FROM player_impact_career;

-- dim_match: one row per chase that has win-probability data, with a readable label
CREATE OR REPLACE VIEW dim_match AS
SELECT  m.match_id, m.season, m.match_date, m.venue, m.match_type, m.winner,
        CONCAT(DATE_FORMAT(m.match_date, '%Y-%m-%d'), ' | ', w.batting_team,
               ' chasing ', CAST(w.target AS UNSIGNED), ' vs ', w.bowling_team) AS match_label,
        MAX(ABS(w.wpa)) AS biggest_swing
FROM matches m
JOIN win_prob_ball w ON w.match_id = m.match_id
GROUP BY m.match_id, m.season, m.match_date, m.venue, m.match_type, m.winner,
         w.batting_team, w.bowling_team, w.target;


-- -------------------------------------------------------------
-- Quick checks (each should return 0 rows / sensible numbers)
-- -------------------------------------------------------------
SELECT 'team-match rows (expect 2190)' AS check_name, COUNT(*) AS value FROM fact_team_match
UNION ALL SELECT 'dim_match rows (expect 1047)', COUNT(*) FROM dim_match
UNION ALL SELECT 'players', COUNT(*) FROM dim_player
UNION ALL SELECT 'duplicate players in dim (expect 0)',
          COUNT(*) - COUNT(DISTINCT player) FROM dim_player;
