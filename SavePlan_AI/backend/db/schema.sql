-- 실행 로그 (F3013): 세션 단위 구분 + 실행 순서 보장
CREATE TABLE IF NOT EXISTS execution_logs (
    session_id TEXT    NOT NULL,
    seq        INTEGER NOT NULL,
    ts         TEXT    NOT NULL,
    type       TEXT    NOT NULL,
    node       TEXT,
    payload    TEXT,            -- JSON 직렬화
    elapsed_ms INTEGER,
    PRIMARY KEY (session_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_logs_session ON execution_logs(session_id, seq);

-- 저축 실행 계획 (F3015~F3016). 금리는 매월 바뀌므로 근거(공시월·금리)를 함께 저장한다.
-- 카카오 지점 정보(이름·주소·전화·URL)는 저장하지 않는다(카카오맵 이용 정책). 사용자가 말한 지역만 남기고
-- 지점은 계획 화면에서 실시간으로 다시 조회한다.
CREATE TABLE IF NOT EXISTS plans (
    plan_id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_amount              INTEGER NOT NULL,
    save_trm                 INTEGER NOT NULL,
    monthly_amount           INTEGER NOT NULL,
    fin_co_no                TEXT    NOT NULL,
    fin_prdt_cd              TEXT    NOT NULL,
    bank_name                TEXT    NOT NULL,
    product_name             TEXT    NOT NULL,
    applied_intr_rate        REAL    NOT NULL,
    max_intr_rate            REAL,
    rate_type                TEXT    NOT NULL,
    rsrv_type                TEXT,
    dcls_month               TEXT    NOT NULL,
    join_way                 TEXT,
    expected_after_tax_total INTEGER NOT NULL,
    plan_date                TEXT    NOT NULL,
    start_time               TEXT,
    end_time                 TEXT,
    region                   TEXT,
    created_at               TEXT    NOT NULL,
    updated_at               TEXT
);
CREATE INDEX IF NOT EXISTS idx_plans_date ON plans(plan_date);
