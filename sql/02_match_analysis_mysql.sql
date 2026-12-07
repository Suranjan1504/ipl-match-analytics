-- =============================================================
-- IPL Analytics | 02_match_analysis.sql  (MySQL 8.0+)
-- Day 2: Team & match-level questions
-- Techniques used: CTEs, window functions (RANK, LAG, ROW_NUMBER),
-- CASE bucketing, conditional aggregation, gaps-and-islands, views
-- Requires MySQL 8.0+ (CTEs and window functions).
-- =============================================================

-- -------------------------------------------------------------
-- Reusable view: one row per team-innings (runs, wickets, balls)
-- Super overs excluded. Used by several queries + Power BI later.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW vw_innings AS
SELECT  d.match_id,
        d.inning,
        d.season,
        d.venue,
        d.batting_team,
        d.bowling_team,
        SUM(d.total_runs)        AS runs,
        SUM(d.is_wicket)         AS wickets,
        SUM(d.is_legal_ball)     AS legal_balls,
        SUM(d.is_six)            AS sixes,
        SUM(d.is_four)           AS fours
FROM deliveries d
WHERE d.is_super_over = 0
GROUP BY d.match_id, d.inning, d.season, d.venue, d.batting_team, d.bowling_team;


-- Q1. All-time team record: matches, wins, win %, titles
WITH team_matches AS (
    SELECT team1 AS team, winner, match_type, has_result FROM matches
    UNION ALL
    SELECT team2 AS team, winner, match_type, has_result FROM matches
)
SELECT  team,
        COUNT(*)                                             AS played,
        COUNT(CASE WHEN winner = team THEN 1 END)            AS won,
        ROUND(100.0 * COUNT(CASE WHEN winner = team THEN 1 END)
              / NULLIF(COUNT(CASE WHEN has_result = 1 THEN 1 END), 0), 1) AS win_pct,
        COUNT(CASE WHEN match_type = 'Final' AND winner = team THEN 1 END) AS titles
FROM team_matches
GROUP BY team
HAVING COUNT(*) >= 40
ORDER BY titles DESC, win_pct DESC;


-- Q2. The toss: how often captains choose to field, and does it pay off?
SELECT  season,
        ROUND(100.0 * AVG(CASE WHEN toss_decision = 'field' THEN 1 ELSE 0 END), 1)        AS pct_chose_field,
        ROUND(100.0 * AVG(CASE WHEN has_result = 1 THEN toss_winner_won END), 1)          AS toss_winner_win_pct,
        ROUND(100.0 * AVG(CASE WHEN has_result = 1 THEN 1 - bat_first_won END), 1)        AS chasing_win_pct
FROM matches
GROUP BY season
ORDER BY season;


-- Q3. Venue personality: bat-first vs chase win % and toss impact (min 25 matches)
SELECT  venue,
        COUNT(*)                                                  AS matches,
        ROUND(100.0 * AVG(bat_first_won), 1)                      AS bat_first_win_pct,
        ROUND(100.0 * AVG(1 - bat_first_won), 1)                  AS chase_win_pct,
        ROUND(100.0 * AVG(toss_winner_won), 1)                    AS toss_winner_win_pct,
        CASE WHEN AVG(1 - bat_first_won) >= 0.55 THEN 'Chasing ground'
             WHEN AVG(bat_first_won)     >= 0.55 THEN 'Defending ground'
             ELSE 'Balanced' END                                  AS venue_type
FROM matches
WHERE has_result = 1 AND result <> 'tie'
GROUP BY venue
HAVING COUNT(*) >= 25
ORDER BY chase_win_pct DESC;


-- Q4. Scoring inflation: average 1st-innings score per season + change vs previous season
WITH s AS (
    SELECT season, ROUND(AVG(runs), 1) AS avg_first_inn_score,
           ROUND(AVG(sixes), 1)        AS avg_sixes_per_inn
    FROM vw_innings
    WHERE inning = 1
    GROUP BY season
)
SELECT  season, avg_first_inn_score, avg_sixes_per_inn,
        avg_first_inn_score - LAG(avg_first_inn_score) OVER (ORDER BY season) AS change_vs_prev
FROM s
ORDER BY season;


-- Q5. Run rate by phase and era: where did the extra runs come from?
SELECT  era,
        phase,
        ROUND(6.0 * SUM(total_runs) / SUM(is_legal_ball), 2)          AS run_rate,
        ROUND(100.0 * SUM(is_dot) / COUNT(*), 1)                      AS dot_ball_pct,
        ROUND(1.0 * SUM(is_legal_ball) / NULLIF(SUM(is_wicket), 0), 1) AS balls_per_wicket
FROM deliveries
WHERE is_super_over = 0
GROUP BY era, phase
ORDER BY era, CASE phase WHEN 'Powerplay' THEN 1 WHEN 'Middle' THEN 2 ELSE 3 END;


-- Q6. What is a "safe" first-innings total? Win % for the team batting first, by score band
SELECT  CASE WHEN i.runs < 140 THEN '1. <140'
             WHEN i.runs < 160 THEN '2. 140-159'
             WHEN i.runs < 180 THEN '3. 160-179'
             WHEN i.runs < 200 THEN '4. 180-199'
             WHEN i.runs < 220 THEN '5. 200-219'
             ELSE                   '6. 220+' END        AS score_band,
        COUNT(*)                                          AS innings,
        ROUND(100.0 * AVG(m.bat_first_won), 1)            AS defended_pct,
        ROUND(100.0 * AVG(CASE WHEN m.season >= 2023 THEN m.bat_first_won END), 1) AS defended_pct_2023plus
FROM vw_innings i
JOIN matches m ON m.match_id = i.match_id
WHERE i.inning = 1 AND m.has_result = 1 AND m.result <> 'tie' AND m.method IS NULL
GROUP BY 1
ORDER BY 1;


-- Q7. Big-match temperament: league win % vs playoff win % (teams with 5+ playoff games)
WITH tm AS (
    SELECT team1 AS team, is_playoff,
           CASE WHEN winner = team1 THEN 1 ELSE 0 END AS won
    FROM matches WHERE has_result = 1
    UNION ALL
    SELECT team2, is_playoff,
           CASE WHEN winner = team2 THEN 1 ELSE 0 END
    FROM matches WHERE has_result = 1
)
SELECT  team,
        ROUND(100.0 * AVG(CASE WHEN is_playoff = 0 THEN won END), 1) AS league_win_pct,
        COUNT(CASE WHEN is_playoff = 1 THEN 1 END)                   AS playoff_games,
        ROUND(100.0 * AVG(CASE WHEN is_playoff = 1 THEN won END), 1) AS playoff_win_pct
FROM tm
GROUP BY team
HAVING COUNT(CASE WHEN is_playoff = 1 THEN 1 END) >= 5
ORDER BY playoff_win_pct DESC;


-- Q8. Season standings: rank every team per season by league wins (RANK window function)
WITH tm AS (
    SELECT season, team1 AS team, winner FROM matches WHERE is_playoff = 0
    UNION ALL
    SELECT season, team2, winner FROM matches WHERE is_playoff = 0
),
standings AS (
    SELECT season, team,
           COUNT(CASE WHEN winner = team THEN 1 END) AS league_wins,
           COUNT(*)                                  AS league_games
    FROM tm GROUP BY season, team
)
SELECT  s.season, s.team, s.league_wins, s.league_games,
        RANK() OVER (PARTITION BY s.season ORDER BY s.league_wins DESC) AS league_rank,
        CASE WHEN f.winner = s.team THEN 'Champion' ELSE '' END          AS champion
FROM standings s
LEFT JOIN matches f ON f.season = s.season AND f.match_type = 'Final'
ORDER BY s.season, league_rank;


-- Q9. Did the best league team win the title? (builds on Q8 logic)
-- Split into two CTEs so the window function ranks an already-computed win count.
WITH tm AS (
    SELECT season, team1 AS team, winner FROM matches WHERE is_playoff = 0
    UNION ALL
    SELECT season, team2, winner FROM matches WHERE is_playoff = 0
),
wins AS (
    SELECT season, team,
           COUNT(CASE WHEN winner = team THEN 1 END) AS league_wins
    FROM tm GROUP BY season, team
),
ranked AS (
    SELECT season, team,
           RANK() OVER (PARTITION BY season ORDER BY league_wins DESC) AS rnk
    FROM wins
)
SELECT  f.season, f.winner AS champion, r.rnk AS champion_league_rank
FROM matches f
JOIN ranked r ON r.season = f.season AND r.team = f.winner
WHERE f.match_type = 'Final'
ORDER BY f.season;


-- Q10. Longest winning streak for each team (gaps-and-islands technique)
WITH tm AS (
    SELECT match_id, match_date, team1 AS team,
           CASE WHEN winner = team1 THEN 1 ELSE 0 END AS won
    FROM matches WHERE has_result = 1
    UNION ALL
    SELECT match_id, match_date, team2,
           CASE WHEN winner = team2 THEN 1 ELSE 0 END
    FROM matches WHERE has_result = 1
),
grp AS (
    SELECT team, match_date, won,
           ROW_NUMBER() OVER (PARTITION BY team ORDER BY match_date, match_id)
         - ROW_NUMBER() OVER (PARTITION BY team, won ORDER BY match_date, match_id) AS island
    FROM tm
),
streaks AS (
    SELECT team, island, COUNT(*) AS streak, MIN(match_date) AS from_date, MAX(match_date) AS to_date
    FROM grp WHERE won = 1
    GROUP BY team, island
),
best AS (
    -- replaces PostgreSQL's DISTINCT ON (team); earliest streak wins a tie
    SELECT team, streak, from_date, to_date,
           ROW_NUMBER() OVER (PARTITION BY team ORDER BY streak DESC, from_date) AS rn
    FROM streaks
)
SELECT team, streak AS longest_win_streak, from_date, to_date
FROM best
WHERE rn = 1
ORDER BY team;


-- Q11. Head-to-head: the biggest rivalries (most-played fixtures)
SELECT  LEAST(team1, team2)    AS team_a,
        GREATEST(team1, team2) AS team_b,
        COUNT(*)               AS matches,
        COUNT(CASE WHEN winner = LEAST(team1, team2)    THEN 1 END) AS team_a_wins,
        COUNT(CASE WHEN winner = GREATEST(team1, team2) THEN 1 END) AS team_b_wins
FROM matches
GROUP BY 1, 2
ORDER BY matches DESC
LIMIT 10;


-- Q12. Close-game specialists: record in games decided by <=10 runs or <=2 wickets (or tie)
WITH close_matches AS (
    SELECT * FROM matches
    WHERE (result = 'runs' AND result_margin <= 10)
       OR (result = 'wickets' AND result_margin <= 2)
       OR result = 'tie'
),
tm AS (
    SELECT team1 AS team, winner FROM close_matches
    UNION ALL
    SELECT team2, winner FROM close_matches
)
SELECT  team, COUNT(*) AS close_games,
        COUNT(CASE WHEN winner = team THEN 1 END) AS close_wins,
        ROUND(100.0 * COUNT(CASE WHEN winner = team THEN 1 END) / COUNT(*), 1) AS close_win_pct
FROM tm
GROUP BY team
HAVING COUNT(*) >= 15
ORDER BY close_win_pct DESC;
