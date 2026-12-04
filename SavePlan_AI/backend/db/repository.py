"""SQLite 저장소: 실행 로그 + 계획. DB 경로는 환경변수 SAVEPLAN_DB(기본 saveplan.db)."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")

PLAN_COLUMNS = [
    "goal_amount", "save_trm", "monthly_amount", "fin_co_no", "fin_prdt_cd", "bank_name",
    "product_name", "applied_intr_rate", "max_intr_rate", "rate_type", "rsrv_type",
    "dcls_month", "join_way", "expected_after_tax_total", "plan_date", "start_time",
    "end_time", "region",
]
# PUT으로 수정 가능한 핵심 값 (F3016)
PLAN_EDITABLE = ["monthly_amount", "plan_date", "start_time", "end_time", "region"]
# 예전 버전이 저장하던 카카오 지점 정보 열. 남아 있으면 지운다 (_migrate_plans)
OLD_KAKAO_COLUMNS = ["branch_name", "branch_address", "branch_phone", "branch_url"]
# 사용자가 직접 고칠 수는 없고, 월 납입액이 바뀌면 서버가 다시 계산해 넣는 값 (F3016)
PLAN_DERIVED = ["expected_after_tax_total"]


def db_path() -> str:
    return os.getenv("SAVEPLAN_DB", "saveplan.db")


@contextmanager
def connect():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.executescript(SCHEMA.read_text(encoding="utf-8"))
        _migrate_plans(c)


def _migrate_plans(c) -> None:
    """예전 DB에 저장된 카카오 지점 정보를 없애고 region 열을 만든다. 여러 번 돌아도 안전하다."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(plans)")}
    if "region" not in cols:
        c.execute("ALTER TABLE plans ADD COLUMN region TEXT")
    for col in OLD_KAKAO_COLUMNS:
        if col in cols:
            try:  # SQLite 3.35 이상: 열 자체를 지운다
                c.execute(f"ALTER TABLE plans DROP COLUMN {col}")
            except sqlite3.OperationalError:  # 더 오래된 SQLite: 값만 비운다
                c.execute(f"UPDATE plans SET {col}=NULL WHERE {col} IS NOT NULL")


# ---------------------------------------------------------------- 실행 로그
def insert_execution_log(event: dict) -> None:
    init_db()
    row = (event["session_id"], event["seq"], event["ts"], event["type"], event.get("node"),
           json.dumps(event.get("payload") or {}, ensure_ascii=False, default=str),
           event.get("elapsed_ms"))
    with connect() as c:
        try:
            c.execute("INSERT INTO execution_logs VALUES (?,?,?,?,?,?,?)", row)
        except sqlite3.IntegrityError:
            # 서버 재시작 등으로 seq가 겹치면 기존 기록을 덮지 않고 뒤에 이어 붙인다
            nxt = c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM execution_logs WHERE session_id=?",
                            (event["session_id"],)).fetchone()[0]
            c.execute("INSERT INTO execution_logs VALUES (?,?,?,?,?,?,?)", (row[0], nxt) + row[2:])


def list_sessions() -> list[dict]:
    init_db()
    with connect() as c:
        rows = c.execute("""SELECT session_id, COUNT(*) AS event_count,
                            MIN(ts) AS started_at, MAX(ts) AS ended_at
                            FROM execution_logs GROUP BY session_id
                            ORDER BY started_at DESC""").fetchall()
    return [dict(r) for r in rows]


def get_session_events(session_id: str) -> list[dict]:
    init_db()
    with connect() as c:
        rows = c.execute("SELECT * FROM execution_logs WHERE session_id=? ORDER BY seq",
                         (session_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else {}
        out.append(d)
    return out


def delete_session(session_id: str) -> int:
    init_db()
    with connect() as c:
        return c.execute("DELETE FROM execution_logs WHERE session_id=?", (session_id,)).rowcount


# ---------------------------------------------------------------- 계획
def insert_plan(p: dict) -> int:
    init_db()
    cols = PLAN_COLUMNS + ["created_at"]
    vals = [p.get(k) for k in PLAN_COLUMNS] + [datetime.now().isoformat(timespec="seconds")]
    with connect() as c:
        cur = c.execute(f"INSERT INTO plans ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
        return cur.lastrowid


def get_plan(plan_id: int) -> dict | None:
    init_db()
    with connect() as c:
        r = c.execute("SELECT * FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
    return dict(r) if r else None


def list_plans() -> list[dict]:
    init_db()
    with connect() as c:
        rows = c.execute("SELECT * FROM plans ORDER BY plan_date, start_time, plan_id").fetchall()
    return [dict(r) for r in rows]


def update_plan(plan_id: int, fields: dict) -> bool:
    init_db()
    fields = {k: v for k, v in fields.items() if k in PLAN_EDITABLE + PLAN_DERIVED}
    fields["updated_at"] = datetime.now().isoformat(timespec="seconds")
    sets = ",".join(f"{k}=?" for k in fields)
    with connect() as c:
        return c.execute(f"UPDATE plans SET {sets} WHERE plan_id=?",
                         [*fields.values(), plan_id]).rowcount > 0


def delete_plan(plan_id: int) -> bool:
    init_db()
    with connect() as c:
        return c.execute("DELETE FROM plans WHERE plan_id=?", (plan_id,)).rowcount > 0


def find_overlaps(plan_date: str, start_time: str | None, end_time: str | None,
                  exclude_id: int | None = None) -> list[dict]:
    """같은 날짜에 시간이 겹치는 계획 (F3015). 시각이 없으면 겹침 판단을 하지 않는다."""
    if not (start_time and end_time):
        return []
    init_db()
    with connect() as c:
        rows = c.execute("""SELECT plan_id, bank_name, region, start_time, end_time FROM plans
                            WHERE plan_date=? AND start_time IS NOT NULL AND end_time IS NOT NULL
                            AND start_time < ? AND end_time > ? AND plan_id != ?""",
                         (plan_date, end_time, start_time, exclude_id or -1)).fetchall()
    return [dict(r) for r in rows]
