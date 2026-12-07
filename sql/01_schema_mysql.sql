-- =============================================================
-- IPL Analytics | 01_schema.sql  (MySQL 8.0+)
-- Builds the tables. Run once; load_to_sql.py runs it for you.
-- =============================================================
DROP TABLE IF EXISTS deliveries;
DROP TABLE IF EXISTS matches;

CREATE TABLE matches (
    match_id         INT PRIMARY KEY,
    season           SMALLINT     NOT NULL,
    city             VARCHAR(50),
    match_date       DATE         NOT NULL,
    match_type       VARCHAR(30)  NOT NULL,
    player_of_match  VARCHAR(60),
    venue            VARCHAR(120) NOT NULL,
    team1            VARCHAR(60)  NOT NULL,
    team2            VARCHAR(60)  NOT NULL,
    toss_winner      VARCHAR(60)  NOT NULL,
    toss_decision    VARCHAR(10)  NOT NULL,
    winner           VARCHAR(60),
    result           VARCHAR(20)  NOT NULL,
    result_margin    DECIMAL(8,2),   -- bare NUMERIC in MySQL means DECIMAL(10,0) and would drop decimals
    target_runs      DECIMAL(8,2),
    target_overs     DECIMAL(8,2),
    super_over       CHAR(1),
    method           VARCHAR(10),
    umpire1          VARCHAR(60),
    umpire2          VARCHAR(60),
    is_playoff       SMALLINT,
    toss_winner_won  SMALLINT,
    batting_first    VARCHAR(60),
    bat_first_won    SMALLINT,
    has_result       SMALLINT,
    era              VARCHAR(30)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE deliveries (
    delivery_id      INT AUTO_INCREMENT PRIMARY KEY,
    match_id         INT NOT NULL,
    inning           SMALLINT NOT NULL,
    batting_team     VARCHAR(60) NOT NULL,
    bowling_team     VARCHAR(60) NOT NULL,
    over_no          SMALLINT NOT NULL,   -- "over" is a reserved word in SQL
    ball             SMALLINT NOT NULL,
    batter           VARCHAR(60) NOT NULL,
    bowler           VARCHAR(60) NOT NULL,
    non_striker      VARCHAR(60),
    batsman_runs     SMALLINT NOT NULL,
    extra_runs       SMALLINT NOT NULL,
    total_runs       SMALLINT NOT NULL,
    extras_type      VARCHAR(15),
    is_wicket        SMALLINT NOT NULL,
    player_dismissed VARCHAR(60),
    dismissal_kind   VARCHAR(30),
    fielder          VARCHAR(60),
    phase            VARCHAR(10),
    is_legal_ball    SMALLINT,
    is_ball_faced    SMALLINT,
    is_four          SMALLINT,
    is_six           SMALLINT,
    is_dot           SMALLINT,
    is_bowler_wicket SMALLINT,
    bowler_runs      SMALLINT,
    season           SMALLINT,
    venue            VARCHAR(120),
    era              VARCHAR(30),
    is_super_over    SMALLINT,
    FOREIGN KEY (match_id) REFERENCES matches(match_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Indexes on the columns we filter / join on most
CREATE INDEX idx_del_match  ON deliveries(match_id);
CREATE INDEX idx_del_batter ON deliveries(batter);
CREATE INDEX idx_del_bowler ON deliveries(bowler);
CREATE INDEX idx_del_season ON deliveries(season);
CREATE INDEX idx_m_season   ON matches(season);
