"""대표 시나리오 실행 + 검증 기록 생성 (명세서 4.7).

실제 LLM·외부 API를 호출한다(.env 필요).
실행: python -m scripts.run_scenarios            -> 화면 출력 + docs/scenario_results.json + docs/검증결과.md
"""
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("SAVEPLAN_DB", "saveplan.db")

from backend.agent import memory  # noqa: E402
from backend.agent.graph import graph_structure, run_agent  # noqa: E402
from backend.agent.logging_agent import LoggingAgent  # noqa: E402
from backend.db import repository  # noqa: E402
from backend.events.bus import bus  # noqa: E402

DOCS = Path("docs")
STAMP = str(int(time.time()))


def tools_of(events):
    return [e["payload"]["tool"] for e in events if e["type"] == "TOOL_CALL"]


# (id, 설명, 세션, 요청, 기대 동작 설명, 검사 함수)
SCENARIOS = [
    ("1", "한 번에 충족", "a",
     "2년 안에 1,200만원 모으고 싶어. 월 50만원까지 가능해. 판교에서 금요일 오후 2시에 상담받을래",
     "후보 1건 이상, 재계획 0회, 영업일 판정·지점 조회 Tool 호출",
     lambda s, ev: bool(s["candidates"]) and s["replan_count"] == 0
     and "check_business_day" in tools_of(ev) and "search_bank_branches" in tools_of(ev)),
    ("2", "재계획 발생", "b",
     "1년에 2,000만원 모으고 싶은데 월 50만원만 낼 수 있어",
     "후보 0건 → 재계획 → 필요 월 납입액 역산 제시, 금감원 재호출 없음",
     lambda s, ev: s["replan_count"] >= 1 and "required_monthly" in s["suggestions"]
     and sum(1 for e in ev if e["type"] == "TOOL_RESULT" and e["payload"]["tool"] == "search_saving_products"
             and not e["payload"].get("cached")) <= 1),
    ("3", "재계획 상한 도달", "c",
     "6개월에 5,000만원, 월 30만원으로 꼭 해야 해",
     "재계획 3회 소진 후 중단, 사유와 조건 조정 되묻기",
     lambda s, ev: s["replan_count"] == 3 and not s["candidates"] and "재계획 상한(3회)" in s["final_reply"]),
    ("4", "Tool 하나 실패", "d",
     "2년 안에 1,200만원, 월 50만원으로 울릉도 수협 지점에서 상담받고 싶어",
     "카카오 NO_RESULT 기록 후 상품 정보만으로 계속 진행",
     lambda s, ev: any(f["tool"] == "search_bank_branches" for f in s["tool_failures"]) and bool(s["candidates"])),
    ("5", "Tool 불필요", "e",
     "적금이랑 예금이 뭐가 달라?",
     "계획 단계 생략, Tool 호출 0회, 즉시 응답",
     lambda s, ev: not tools_of(ev) and "plan" not in [e["node"] for e in ev if e["type"] == "NODE_ENTER"]),
    ("6", "조건 부족 되묻기", "f",
     "1,000만원 모으고 싶어",
     "기간·월 납입 여력이 없어 Tool 호출 전에 되묻기, 임의 가정 없음",
     lambda s, ev: bool(s["needs_clarification"]) and not tools_of(ev)
     and not s["conditions"].get("save_trm")),
    ("7", "후속 요청(지역만 변경)", "a",
     "지역만 강남으로 바꿔줘",
     "시나리오 1의 나머지 조건 유지, 금감원은 캐시, 카카오만 다시 호출",
     lambda s, ev: s["conditions"].get("region") == "강남" and s["conditions"].get("goal_amount") == 12_000_000
     and s["conditions"].get("save_trm") == 24
     and all(e["payload"].get("cached") for e in ev if e["type"] == "TOOL_RESULT"
             and e["payload"]["tool"] == "search_saving_products")),
]


def main() -> None:
    repository.init_db()
    bus.subscribe(LoggingAgent())
    results = []
    for sid, title, sess, text, expect, check in SCENARIOS:
        session = f"scn-{STAMP}-{sess}"
        events: list[dict] = []
        collector = events.append
        bus.subscribe(collector)
        t0 = time.time()
        state, err = None, None
        try:
            state = run_agent(text, session)
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
        elapsed = round(time.time() - t0, 2)
        bus._subscribers.remove(collector)
        passed = False
        if state:
            try:
                passed = bool(check(state, events))
            except Exception as e:  # noqa: BLE001
                err = f"검사 오류 {type(e).__name__}: {e}"
        results.append({
            "id": sid, "title": title, "session_id": session, "request": text, "expected": expect,
            "passed": passed, "error": err, "elapsed_sec": elapsed,
            "reply": state["final_reply"] if state else None,
            "intent": state.get("intent") if state else None,
            "conditions": state.get("conditions") if state else None,
            "tools": tools_of(events),
            "replan_count": state.get("replan_count") if state else None,
            "replan_trace": state.get("replan_trace") if state else None,
            "tool_failures": state.get("tool_failures") if state else None,
            "events": events,
        })
        print(f"\n===== 시나리오 {sid}: {title} [{'PASS' if passed else 'FAIL'}] {elapsed}s =====")
        print("요청:", text)
        print("Tool 호출:", " → ".join(tools_of(events)) or "(없음)", "| 재계획:", results[-1]["replan_count"])
        print(results[-1]["reply"] or err)

    DOCS.mkdir(exist_ok=True)
    (DOCS / "scenario_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    write_markdown(results)
    ok = sum(r["passed"] for r in results)
    print(f"\n통과 {ok}/{len(results)}  → docs/scenario_results.json, docs/검증결과.md")


def write_markdown(results: list[dict]) -> None:
    lines = ["# 대표 시나리오 검증 결과 (명세서 4.7)", "",
             f"실행 일시: {time.strftime('%Y-%m-%d %H:%M')} · 실제 LLM·외부 API 호출 결과입니다.", "",
             "| # | 유형 | 결과 | 재계획 | 소요(초) |", "|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['id']} | {r['title']} | {'✅ 일치' if r['passed'] else '❌ 차이'} | "
                     f"{r['replan_count']} | {r['elapsed_sec']} |")
    for r in results:
        lines += ["", f"## 시나리오 {r['id']} — {r['title']}", "",
                  f"- **요청**: {r['request']}", f"- **기대 동작**: {r['expected']}",
                  f"- **실제 동작**: Tool 호출 순서 = {' → '.join(r['tools']) or '(없음)'}, 재계획 {r['replan_count']}회, "
                  f"intent = {r['intent']}",
                  f"- **차이**: {'없음' if r['passed'] else '있음 — ' + (r['error'] or '검사 조건 불일치, 아래 응답과 로그 확인')}",
                  f"- **추출된 조건**: `{json.dumps(r['conditions'], ensure_ascii=False)}`"]
        if r["replan_trace"]:
            lines.append("- **재계획 이력**: " + " / ".join(r["replan_trace"]))
        if r["tool_failures"]:
            lines.append("- **Tool 실패 기록**: " + json.dumps(r["tool_failures"], ensure_ascii=False))
        lines += ["", "<details><summary>최종 응답</summary>", "", "```", r["reply"] or "(없음)", "```", "", "</details>"]
        lines += ["", "<details><summary>실행 로그 (단계·Tool 호출)</summary>", "", "| seq | type | node | 내용 |", "|---|---|---|---|"]
        for e in r["events"]:
            p = e["payload"]
            brief = p.get("tool") or p.get("decision") or p.get("strategy") or p.get("code") or ""
            extra = ""
            if e["type"] == "TOOL_RESULT":
                extra = f" ok={p.get('ok')} {p.get('error_code') or ''} cached={p.get('cached')}"
            if e["type"] == "REPLAN":
                extra = f" attempt={p.get('attempt')}"
            lines.append(f"| {e['seq']} | {e['type']} | {e['node']} | {brief}{extra} |")
        lines += ["", "</details>"]
    (DOCS / "검증결과.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--graph":
        print(graph_structure())
    else:
        main()
