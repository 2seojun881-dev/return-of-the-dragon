-- 울산 · 운영자 계정은 등록한 그 휴대폰에서만 접속 (기기 키의 해시)
ALTER TABLE ul_accounts ADD COLUMN dev TEXT NOT NULL DEFAULT '';
