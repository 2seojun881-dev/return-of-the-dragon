-- 울산 드라이브 · 캐릭터 (용의 귀환 계정과 따로)
CREATE TABLE IF NOT EXISTS ul_accounts (
  name     TEXT PRIMARY KEY,          -- 캐릭터 이름 = 아이디 (2~8자)
  salt     TEXT NOT NULL,
  hash     TEXT NOT NULL,             -- PBKDF2-SHA256(비밀번호)
  gender   TEXT NOT NULL,             -- 'm' | 'f'
  age      INTEGER NOT NULL,
  created  INTEGER NOT NULL,
  fails    INTEGER NOT NULL DEFAULT 0,
  lock_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ul_sessions (
  tok      TEXT PRIMARY KEY,          -- SHA-256(접속 토큰)
  name     TEXT NOT NULL,
  created  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ul_sessions_name ON ul_sessions(name);
