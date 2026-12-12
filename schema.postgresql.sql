CREATE TABLE IF NOT EXISTS games (
    url TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    pgn TEXT NOT NULL,
    end_time INTEGER NOT NULL,
    analyzed_engine TEXT,
    analyzed_depth INTEGER,
    analyzed_threshold INTEGER
);

CREATE TABLE IF NOT EXISTS puzzles (
    id TEXT PRIMARY KEY,
    game_url TEXT NOT NULL REFERENCES games(url) ON DELETE CASCADE,
    username TEXT NOT NULL,
    played_at INTEGER NOT NULL,
    white TEXT NOT NULL,
    black TEXT NOT NULL,
    result TEXT NOT NULL,
    move_number INTEGER NOT NULL,
    fen TEXT NOT NULL,
    side_to_move TEXT NOT NULL,
    best_move TEXT NOT NULL,
    solution TEXT NOT NULL,
    played_move TEXT NOT NULL,
    error_type TEXT,
    category TEXT NOT NULL,
    best_score_cp INTEGER NOT NULL,
    played_score_cp INTEGER NOT NULL,
    regret_cp INTEGER NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'new'
);
ALTER TABLE puzzles ADD COLUMN IF NOT EXISTS error_type TEXT;

CREATE TABLE IF NOT EXISTS attempts (
    id BIGSERIAL PRIMARY KEY,
    puzzle_id TEXT NOT NULL REFERENCES puzzles(id) ON DELETE CASCADE,
    attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP::text,
    move_uci TEXT NOT NULL,
    is_correct INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS puzzles_username_idx ON puzzles(username);
CREATE INDEX IF NOT EXISTS attempts_puzzle_idx ON attempts(puzzle_id);
CREATE INDEX IF NOT EXISTS puzzles_review_status_idx
    ON puzzles(username, review_status);

-- Account-scoped tables. Existing unscoped tables above are retained as legacy data.
CREATE TABLE IF NOT EXISTS account_users (
    account_id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    display_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP::text
);

CREATE TABLE IF NOT EXISTS account_games (
    account_id TEXT NOT NULL REFERENCES account_users(account_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    username TEXT NOT NULL,
    pgn TEXT NOT NULL,
    end_time INTEGER NOT NULL,
    analyzed_engine TEXT,
    analyzed_depth INTEGER,
    analyzed_threshold INTEGER,
    PRIMARY KEY (account_id, url)
);

CREATE TABLE IF NOT EXISTS account_puzzles (
    account_id TEXT NOT NULL,
    id TEXT NOT NULL,
    game_url TEXT NOT NULL,
    username TEXT NOT NULL,
    played_at INTEGER NOT NULL,
    white TEXT NOT NULL,
    black TEXT NOT NULL,
    result TEXT NOT NULL,
    move_number INTEGER NOT NULL,
    fen TEXT NOT NULL,
    side_to_move TEXT NOT NULL,
    best_move TEXT NOT NULL,
    solution TEXT NOT NULL,
    played_move TEXT NOT NULL,
    error_type TEXT,
    category TEXT NOT NULL,
    best_score_cp INTEGER NOT NULL,
    played_score_cp INTEGER NOT NULL,
    regret_cp INTEGER NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'new',
    solution_revealed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account_id, id),
    FOREIGN KEY (account_id) REFERENCES account_users(account_id) ON DELETE CASCADE,
    FOREIGN KEY (account_id, game_url)
        REFERENCES account_games(account_id, url) ON DELETE CASCADE
);
ALTER TABLE account_puzzles ADD COLUMN IF NOT EXISTS error_type TEXT;
ALTER TABLE account_puzzles ADD COLUMN IF NOT EXISTS
    solution_revealed INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS account_attempts (
    id BIGSERIAL PRIMARY KEY,
    account_id TEXT NOT NULL,
    puzzle_id TEXT NOT NULL,
    attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP::text,
    move_uci TEXT NOT NULL,
    is_correct INTEGER NOT NULL,
    FOREIGN KEY (account_id, puzzle_id)
        REFERENCES account_puzzles(account_id, id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_settings (
    account_id TEXT NOT NULL REFERENCES account_users(account_id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (account_id, key)
);

CREATE INDEX IF NOT EXISTS account_puzzles_username_idx
    ON account_puzzles(account_id, username);
CREATE INDEX IF NOT EXISTS account_attempts_puzzle_idx
    ON account_attempts(account_id, puzzle_id);
CREATE INDEX IF NOT EXISTS account_puzzles_review_status_idx
    ON account_puzzles(account_id, username, review_status);
