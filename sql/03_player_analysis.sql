-- =============================================================
-- IPL Analytics | 03_player_analysis.sql   (MySQL 8.0+)
-- Day 3: Player-level analysis
-- Techniques: views on CTEs, LEFT JOIN anti-patterns, ROW_NUMBER,
-- conditional aggregation, NULLIF guards, STDDEV, self-joins
-- =============================================================
USE ipl;

-- -------------------------------------------------------------
-- VIEW 1: one row per batter per match (the building block)
-- "Out" comes from player_dismissed, NOT from the striker column,
-- because a non-striker can be run out. Retired hurt = not out.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW vw_batter_innings AS
WITH bat AS (
    SELECT  match_id, season, batting_team, batter,
            SUM(batsman_runs)  AS runs,
            SUM(is_ball_faced) AS balls,
            SUM(is_four)       AS fours,
            SUM(is_six)        AS sixes,
            SUM(CASE WHEN is_ball_faced = 1 AND batsman_runs = 0 THEN 1 ELSE 0 END) AS dots
    FROM deliveries
    WHERE is_super_over = 0
    GROUP BY match_id, season, batting_team, batter
),
outs AS (
    SELECT match_id, player_dismissed AS batter, 1 AS is_out
    FROM deliveries
    WHERE is_super_over = 0
      AND player_dismissed IS NOT NULL
      AND dismissal_kind <> 'retired hurt'
    GROUP BY match_id, player_dismissed
)
SELECT b.*, COALESCE(o.is_out, 0) AS is_out
FROM bat b
LEFT JOIN outs o ON o.match_id = b.match_id AND o.batter = b.batter;


-- -------------------------------------------------------------
-- VIEW 2: one row per bowler per match
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW vw_bowler_innings AS
SELECT  match_id, season, bowling_team, bowler,
        SUM(is_legal_ball)                                        AS balls,
        SUM(bowler_runs)                                          AS runs_conceded,
        SUM(is_bowler_wicket)                                     AS wickets,
        SUM(CASE WHEN is_legal_ball = 1 AND total_runs = 0 THEN 1 ELSE 0 END) AS dots,
        SUM(is_four + is_six)                                     AS boundaries_conceded
FROM deliveries
WHERE is_super_over = 0
GROUP BY match_id, season, bowling_team, bowler;


-- -------------------------------------------------------------
-- VIEW 3: career batting summary (Power BI will use this)
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW vw_batting_career AS
SELECT  batter,
        COUNT(*)                                                    AS innings,
        SUM(runs)                                                   AS runs,
        SUM(balls)                                                  AS balls,
        SUM(is_out)                                                 AS outs,
        ROUND(SUM(runs) / NULLIF(SUM(is_out), 0), 2)                AS average,
        ROUND(100 * SUM(runs) / NULLIF(SUM(balls), 0), 2)           AS strike_rate,
        SUM(CASE WHEN runs >= 50 AND runs < 100 THEN 1 ELSE 0 END)  AS fifties,
        SUM(CASE WHEN runs >= 100 THEN 1 ELSE 0 END)                AS hundreds,
        SUM(fours)                                                  AS fours,
        SUM(sixes)                                                  AS sixes,
        ROUND(100 * (4 * SUM(fours) + 6 * SUM(sixes)) / NULLIF(SUM(runs), 0), 1) AS boundary_run_pct,
        ROUND(100 * SUM(dots) / NULLIF(SUM(balls), 0), 1)           AS dot_pct
FROM vw_batter_innings
GROUP BY batter;


-- -------------------------------------------------------------
-- VIEW 4: career bowling summary
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW vw_bowling_career AS
SELECT  bowler,
        COUNT(*)                                                    AS innings,
        SUM(balls)                                                  AS balls,
        SUM(runs_conceded)                                          AS runs_conceded,
        SUM(wickets)                                                AS wickets,
        ROUND(6 * SUM(runs_conceded) / NULLIF(SUM(balls), 0), 2)    AS economy,
        ROUND(SUM(runs_conceded) / NULLIF(SUM(wickets), 0), 2)      AS average,
        ROUND(SUM(balls) / NULLIF(SUM(wickets), 0), 1)              AS strike_rate,
        ROUND(100 * SUM(dots) / NULLIF(SUM(balls), 0), 1)           AS dot_pct,
        SUM(CASE WHEN wickets >= 4 THEN 1 ELSE 0 END)               AS four_wkt_hauls
FROM vw_bowler_innings
GROUP BY bowler;


-- Q1. Batting leaderboard: top 15 run scorers with quality metrics
SELECT * FROM vw_batting_career
WHERE runs >= 1000
ORDER BY runs DESC
LIMIT 15;


-- Q2. Bowling leaderboard: top 15 wicket takers
SELECT * FROM vw_bowling_career
WHERE wickets >= 50
ORDER BY wickets DESC
LIMIT 15;


-- Q3. Orange Cap & Purple Cap winners for every season (ROW_NUMBER per season)
WITH bat AS (
    SELECT season, batter, SUM(runs) AS runs,
           ROW_NUMBER() OVER (PARTITION BY season ORDER BY SUM(runs) DESC) AS rn
    FROM vw_batter_innings GROUP BY season, batter
),
bowl AS (
    SELECT season, bowler, SUM(wickets) AS wickets,
           ROUND(6 * SUM(runs_conceded) / SUM(balls), 2) AS economy,
           ROW_NUMBER() OVER (PARTITION BY season
                              ORDER BY SUM(wickets) DESC, SUM(runs_conceded) / SUM(balls)) AS rn
    FROM vw_bowler_innings GROUP BY season, bowler
)
SELECT  b.season, b.batter AS orange_cap, b.runs,
        w.bowler AS purple_cap, w.wickets, w.economy
FROM bat b
JOIN bowl w ON w.season = b.season AND w.rn = 1
WHERE b.rn = 1
ORDER BY b.season;


-- Q4. Death-over hitters (overs 16-20), minimum 250 balls faced
SELECT  batter,
        SUM(is_ball_faced)                                            AS balls,
        SUM(batsman_runs)                                             AS runs,
        ROUND(100 * SUM(batsman_runs) / SUM(is_ball_faced), 1)        AS death_sr,
        ROUND(SUM(is_ball_faced) / NULLIF(SUM(is_four + is_six), 0), 1) AS balls_per_boundary
FROM deliveries
WHERE phase = 'Death' AND is_super_over = 0
GROUP BY batter
HAVING SUM(is_ball_faced) >= 250
ORDER BY death_sr DESC
LIMIT 15;


-- Q5. Death-over bowlers, minimum 600 legal balls. Lowest economy = best
SELECT  bowler,
        SUM(is_legal_ball)                                               AS balls,
        ROUND(6 * SUM(bowler_runs) / SUM(is_legal_ball), 2)              AS death_economy,
        SUM(is_bowler_wicket)                                            AS wickets,
        ROUND(100 * SUM(CASE WHEN is_legal_ball = 1 AND total_runs = 0 THEN 1 ELSE 0 END)
              / SUM(is_legal_ball), 1)                                   AS dot_pct
FROM deliveries
WHERE phase = 'Death' AND is_super_over = 0
GROUP BY bowler
HAVING SUM(is_legal_ball) >= 600
ORDER BY death_economy
LIMIT 15;


-- Q6. Powerplay bowlers, minimum 600 legal balls
SELECT  bowler,
        SUM(is_legal_ball)                                    AS balls,
        ROUND(6 * SUM(bowler_runs) / SUM(is_legal_ball), 2)   AS pp_economy,
        SUM(is_bowler_wicket)                                 AS wickets
FROM deliveries
WHERE phase = 'Powerplay' AND is_super_over = 0
GROUP BY bowler
HAVING SUM(is_legal_ball) >= 600
ORDER BY pp_economy
LIMIT 10;


-- Q7. Batter vs bowler matchups: who dominates whom? (min 40 balls)
SELECT  batter, bowler,
        SUM(is_ball_faced)                                     AS balls,
        SUM(batsman_runs)                                      AS runs,
        ROUND(100 * SUM(batsman_runs) / SUM(is_ball_faced), 1) AS strike_rate,
        SUM(CASE WHEN player_dismissed = batter AND is_bowler_wicket = 1 THEN 1 ELSE 0 END) AS dismissals
FROM deliveries
WHERE is_super_over = 0
GROUP BY batter, bowler
HAVING SUM(is_ball_faced) >= 40
ORDER BY dismissals DESC, strike_rate
LIMIT 15;


-- Q8. Consistency: % of innings with 30+ runs and variability (min 60 innings)
SELECT  batter,
        COUNT(*)                                                       AS innings,
        ROUND(AVG(runs), 1)                                            AS avg_runs_per_inn,
        ROUND(100 * AVG(CASE WHEN runs >= 30 THEN 1 ELSE 0 END), 1)    AS pct_30_plus,
        ROUND(100 * AVG(CASE WHEN runs < 10  THEN 1 ELSE 0 END), 1)    AS pct_under_10,
        ROUND(STDDEV_SAMP(runs) / AVG(runs), 2)                        AS coeff_of_variation
FROM vw_batter_innings
GROUP BY batter
HAVING COUNT(*) >= 60
ORDER BY pct_30_plus DESC
LIMIT 15;


-- Q9. Chase masters: strike rate & average in successful vs failed chases (min 40 chase innings)
SELECT  bi.batter,
        COUNT(*)                                                                  AS chase_innings,
        ROUND(SUM(CASE WHEN m.winner = bi.batting_team THEN bi.runs END)
              / NULLIF(SUM(CASE WHEN m.winner = bi.batting_team THEN bi.is_out END), 0), 1) AS avg_in_won_chases,
        ROUND(100 * AVG(CASE WHEN m.winner = bi.batting_team THEN 1 ELSE 0 END), 1)      AS chase_win_pct,
        ROUND(100 * SUM(bi.runs) / SUM(bi.balls), 1)                              AS chase_sr
FROM vw_batter_innings bi
JOIN matches m ON m.match_id = bi.match_id
WHERE bi.batting_team <> m.batting_first          -- 2nd innings = chasing
  AND m.has_result = 1 AND m.method IS NULL
GROUP BY bi.batter
HAVING COUNT(*) >= 40
ORDER BY avg_in_won_chases DESC
LIMIT 15;


-- Q10. All-rounders: 1000+ runs AND 50+ wickets (join of the two career views)
SELECT  bt.batter                AS player,
        bt.runs, bt.strike_rate  AS bat_sr,
        bw.wickets, bw.economy
FROM vw_batting_career bt
JOIN vw_bowling_career bw ON bw.bowler = bt.batter
WHERE bt.runs >= 1000 AND bw.wickets >= 50
ORDER BY bt.runs + 20 * bw.wickets DESC;


-- Q11. Most Player-of-the-Match awards + awards per match played
WITH pom AS (
    SELECT player_of_match AS player, COUNT(*) AS awards
    FROM matches WHERE player_of_match IS NOT NULL
    GROUP BY player_of_match
),
played AS (
    SELECT player, COUNT(DISTINCT match_id) AS matches
    FROM (SELECT match_id, batter AS player FROM deliveries
          UNION ALL
          SELECT match_id, bowler FROM deliveries) x
    GROUP BY player
)
SELECT  p.player, p.awards, pl.matches,
        ROUND(100 * p.awards / pl.matches, 1) AS award_rate_pct
FROM pom p JOIN played pl ON pl.player = p.player
ORDER BY p.awards DESC
LIMIT 15;


-- Q12. Best fielders: catches, run-outs, stumpings
SELECT  fielder,
        SUM(CASE WHEN dismissal_kind = 'caught'   THEN 1 ELSE 0 END) AS catches,
        SUM(CASE WHEN dismissal_kind = 'run out'  THEN 1 ELSE 0 END) AS run_outs,
        SUM(CASE WHEN dismissal_kind = 'stumped'  THEN 1 ELSE 0 END) AS stumpings,
        COUNT(*)                                                     AS total_dismissals
FROM deliveries
WHERE fielder IS NOT NULL AND is_super_over = 0
GROUP BY fielder
ORDER BY total_dismissals DESC
LIMIT 15;
