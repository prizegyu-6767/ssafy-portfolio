"""LangGraph 노드 (설계서 §5.1): analyze / clarify / plan / execute / judge / replan / respond.

모든 노드는 진입·종료 이벤트를 발행한다. 이벤트 발행은 구독자(로깅 Agent)에 의존하지 않는다.
Tool 실패는 tool_failures에 기록하고 다음 단계로 진행한다 (NF3003).
"""
import functools
import logging
import re
import time
from datetime import date

from ..events import schema as ev
from ..events.bus import bus
from ..tools import cache
from ..tools.errors import NO_REPLAN, ToolError
from ..tools.registry import call_tool
from . import calc, eligibility, llm, memory
from .respond import compose_reply, finalize

logger = logging.getLogger("saveplan.agent")

MAX_REPLAN = 3
REQUIRED = ("goal_amount", "save_trm", "monthly_capacity")
LABELS = {"goal_amount": "목표 금액", "save_trm": "저축 기간", "monthly_capacity": "월 납입 여력"}
TOOLLESS = {"fact", "chitchat", "confirm"}
MAX_CANDIDATES = 10
EXAMPLES_PER_REASON = 3


# ------------------------------------------------------------------ 공통 도우미
def _summary(state: dict) -> dict:
    return {"intent": state.get("intent"), "conditions": state.get("conditions"),
            "candidates": len(state.get("candidates") or []),
            "excluded": sum((state.get("excluded_counts") or {}).values()),
            "replan_count": state.get("replan_count", 0)}


def traced(node: str):
    """노드 진입·종료 이벤트 발행 + 노드 내부 예외를 안전하게 처리."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(state: dict) -> dict:
            sid = state.get("session_id", "default")
            bus.publish(sid, ev.NODE_ENTER, node, {"node": node, "state_summary": _summary(state)})
            t0 = time.time()
            try:
                out = fn(state) or {}
            except Exception as e:  # noqa: BLE001
                logger.exception("node %s failed", node)
                bus.publish(sid, ev.ERROR, node, {"code": "NODE_FAILED", "message": type(e).__name__})
                out = {"fatal": True}
                if node == "respond":
                    out["final_reply"] = finalize("처리 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.")
            bus.publish(sid, ev.NODE_EXIT, node,
                        {"node": node, "state_summary": _summary({**state, **out})},
                        int((time.time() - t0) * 1000))
            return out
        return wrapper
    return deco


def run_tool(state: dict, name: str, args: dict, *, quiet: bool = False) -> dict:
    """Tool 호출 + TOOL_CALL / TOOL_RESULT 이벤트. quiet=True면 이벤트를 직접 발행하지 않는다."""
    sid = state["session_id"]
    if not quiet:
        bus.publish(sid, ev.TOOL_CALL, state.get("_node", "execute"), {"tool": name, "args": args})
    res = call_tool(name, args, sid)
    if not quiet:
        data = res.get("data") or {}
        count = data.get("count") if isinstance(data, dict) else None
        if count is None and isinstance(data, dict):
            for k in ("branches", "options"):
                if k in data:
                    count = len(data[k])
        bus.publish(sid, ev.TOOL_RESULT, state.get("_node", "execute"),
                    {"tool": name, "ok": res["ok"],
                     "error_code": None if res["ok"] else res["error"]["code"],
                     "result_count": count, "cached": res["meta"].get("cached", False)},
                    res["meta"].get("elapsed_ms"))
    return res


def _failure(tool: str, res: dict) -> dict:
    return {"tool": tool, "code": res["error"]["code"], "message": res["error"]["message"]}


def needs_clarification(c: dict) -> list[str]:
    """3개 중 2개 이상이면 나머지는 역산 가능. 1개 이하면 Tool 호출 전에 되묻는다."""
    filled = [k for k in REQUIRED if c.get(k)]
    return [] if len(filled) >= 2 else [k for k in REQUIRED if not c.get(k)]


def _clean_date(value) -> str | None:
    try:
        d = date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return d.isoformat() if d >= date.today() else None  # 지난 날짜는 사용하지 않는다


def _clean_time(value) -> str | None:
    try:
        h, m = str(value).split(":")[:2]
        return f"{int(h):02d}:{int(m):02d}" if 0 <= int(h) < 24 and 0 <= int(m) < 60 else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ 노드
@traced("analyze")
def analyze(state: dict) -> dict:
    sid, msg = state["session_id"], state["message"]
    mem = memory.get(sid)
    prev = mem.get("conditions", {})
    try:
        a = llm.analyze(msg, prev)
    except Exception as e:  # noqa: BLE001 - LLM 실패는 되묻기로 처리
        logger.warning("analyze llm failed: %s", type(e).__name__)
        bus.publish(sid, ev.ERROR, "analyze", {"code": "LLM_FAILED", "message": type(e).__name__})
        return {"intent": "plan", "intent_reason": "요청 분석 실패", "conditions": prev,
                "replan_count": 0, "replan_trace": [], "tool_failures": [], "tool_results": {},
                "candidates": [], "excluded": [], "excluded_counts": {}, "suggestions": {}, "alternatives": [],
                "needs_clarification": list(REQUIRED), "analysis_failed": True}

    new = {k: a.get(k) for k in ("goal_amount", "save_trm", "monthly_capacity", "region",
                                 "product_type", "wants_visit")}
    new["plan_date"] = _clean_date(a.get("plan_date"))
    new["start_time"] = _clean_time(a.get("start_time"))
    cond = memory.merge_conditions(prev, new)
    if cond.get("plan_date") or cond.get("region"):
        cond["wants_visit"] = True if new.get("wants_visit") is not False else cond.get("wants_visit", False)
    cond.setdefault("product_type", "saving")  # 상품 유형을 말하지 않으면 적금
    cond.setdefault("wants_visit", False)
    intent = a.get("intent") or "plan"
    if intent == "modify" and not prev:
        intent = "plan"
    bus.publish(sid, ev.LLM_DECISION, "analyze",
                {"decision": intent, "reason": a.get("intent_reason") or ""})
    return {"intent": intent, "intent_reason": a.get("intent_reason") or "", "conditions": cond,
            "replan_count": 0, "replan_trace": [], "tool_failures": [], "tool_results": {},
            "candidates": [], "excluded": [], "excluded_counts": {}, "suggestions": {}, "alternatives": [],
            "extend_terms": False, "fatal": False, "needs_clarification": []}


@traced("clarify")
def clarify(state: dict) -> dict:
    if state.get("fatal") or state.get("intent") in TOOLLESS:
        return {}
    missing = needs_clarification(state.get("conditions", {}))
    if missing:
        bus.publish(state["session_id"], ev.LLM_DECISION, "clarify",
                    {"decision": "ask_user", "reason": f"조건 부족: {', '.join(missing)}"})
    return {"needs_clarification": missing}


@traced("plan")
def plan(state: dict) -> dict:
    c = state["conditions"]
    steps = [{"tool": "search_saving_products", "reason": "후보 상품 목록과 금리 옵션 확보"}]
    if c.get("plan_date"):
        steps.append({"tool": "check_business_day", "reason": "방문 희망일 영업일 판정"})
    steps.append({"tool": "get_product_detail", "reason": "캐시에서 상품별 옵션·한도·가입조건 조회"})
    if c.get("wants_visit") and c.get("region"):
        steps.append({"tool": "search_bank_branches", "reason": "영업점 가입 가능한 후보의 지역 지점 검색"})
    return {"plan_steps": steps}


@traced("execute")
def execute(state: dict) -> dict:
    if state.get("fatal"):
        return {}
    c = state["conditions"]
    st = {**state, "_node": "execute"}
    failures, results = list(state.get("tool_failures", [])), dict(state.get("tool_results", {}))

    res = run_tool(st, "search_saving_products", {"product_type": c.get("product_type", "saving")})
    if res["ok"]:
        results["search_saving_products"] = {"count": res["data"]["count"], **{
            k: res["meta"].get(k) for k in ("dcls_month", "estimated", "estimated_reason", "cached")}}
    else:
        failures.append(_failure("search_saving_products", res))
        # 키 누락·타임아웃·한도초과, 또는 후보를 아예 못 구한 경우: 더 진행할 수 없다
        return {"tool_failures": failures, "tool_results": results, "fatal": True}

    if c.get("plan_date"):
        r2 = run_tool(st, "check_business_day", {"plan_date": c["plan_date"]})
        if r2["ok"]:
            results["check_business_day"] = r2["data"]
        else:
            failures.append(_failure("check_business_day", r2))
    return {"tool_failures": failures, "tool_results": results,
            "dcls_month": res["meta"].get("dcls_month")}


def _terms(req: int | None, avail: list[int], *, extend: bool, all_terms: bool) -> list[int]:
    if all_terms or not req:
        return avail
    if extend:  # 재계획 1차: 희망보다 긴 기간 옵션
        return [t for t in avail if t > req]
    if req in avail:
        return [req]
    lower, higher = [t for t in avail if t < req], [t for t in avail if t > req]
    return ([max(lower)] if lower else []) + ([min(higher)] if higher else [])


def _clean(text) -> str:
    """상품명에 섞인 줄바꿈·연속 공백을 정리한다."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _limit(base: dict) -> int | None:
    try:
        v = base.get("max_limit")
        return int(v) if v not in (None, "", "0") else None
    except (TypeError, ValueError):
        return None


def _evaluate(state: dict, *, mode: str, terms: list[int], node: str = "judge") -> tuple[list, list, dict]:
    """세션 캐시의 상품을 하나씩 get_product_detail로 읽어 게이트 -> 계산 -> 제약 비교를 한다.
    judge와 재계획 2차(조정안 계산)가 같은 규칙을 쓰도록 한 곳에 둔다. 외부 호출 0회."""
    sid, c = state["session_id"], state["conditions"]
    pt = c.get("product_type", "saving")
    entry = cache.get_product_entry(sid, pt) or {"base": {}, "options": {}}
    goal, trm, monthly = c.get("goal_amount"), c.get("save_trm"), c.get("monthly_capacity")
    wants_visit = bool(c.get("wants_visit") and c.get("region"))
    st = {**state, "_node": node}
    bus.publish(sid, ev.TOOL_CALL, node, {"tool": "get_product_detail",
                                             "args": {"products": len(entry["base"]), "terms": terms}})
    candidates, excluded, counts, n_ok = [], [], {}, 0
    t0 = time.time()

    def exclude(name: str, code: str, reason: str) -> None:
        counts[code] = counts.get(code, 0) + 1
        if sum(1 for e in excluded if e["reason_code"] == code) < EXAMPLES_PER_REASON:
            excluded.append({"product": name, "reason_code": code, "reason": reason})

    for (co, cd) in entry["base"]:
        res = run_tool(st, "get_product_detail",
                       {"product_type": pt, "fin_co_no": co, "fin_prdt_cd": cd}, quiet=True)
        if not res["ok"]:
            continue
        n_ok += 1
        base, opts = res["data"]["base"], res["data"]["options"]
        name = _clean(f"{base.get('kor_co_nm')} {base.get('fin_prdt_nm')}")
        passed, why, warn = eligibility.gate(base, wants_visit)
        if not passed:
            exclude(name, "GATE", why)
            continue
        limit = _limit(base)
        has_free = any(str(o.get("rsrv_type")) == "F" for o in opts)
        oks, fails = [], []
        for o in opts:
            if int(o["save_trm"]) not in terms:
                continue
            rate, rtype, n = o.get("intr_rate"), str(o.get("intr_rate_type") or "S"), int(o["save_trm"])
            if rate in (None, "", 0, "0"):
                fails.append(("NO_RATE", "금리가 공시되지 않아 계산에서 제외했습니다."))
                continue
            if pt == "deposit":
                oks.append({"save_trm": n, "intr_rate": rate, "intr_rate2": o.get("intr_rate2"),
                            "rate_type": rtype, "rsrv_type": None, "monthly": None,
                            "after_tax_total": None, "interest_after_tax": None})
                continue
            if str(o.get("rsrv_type")) == "F":  # 옵션 단위로 제외 (상품 전체가 아님)
                fails.append(("FREE_RSRV", "자유적립식 옵션은 정액 기준으로 계산하지 않았습니다."))
                continue
            if mode == "required_monthly":
                m = calc.required_monthly(goal, rate, n, rtype)
            else:
                m = monthly
            if limit is not None and m > limit:  # 월 납입 한도로 해석 (응답에 명시)
                fails.append(("LIMIT_EXCEEDED",
                              f"월 납입 한도 {limit:,}원을 넘습니다 (필요 월 납입액 약 {m:,}원)."))
                continue
            r = calc.calc_maturity(product_type="saving", intr_rate=rate, save_trm=n, rate_type=rtype,
                                   monthly=m, rsrv_type="S", max_limit=base.get("max_limit"))["data"]
            if mode in ("check", "min_term") and r["after_tax_total"] < goal:
                fails.append(("SHORT_OF_GOAL",
                              f"세후 약 {r['after_tax_total']:,}원으로 목표 {goal:,}원에 부족합니다."))
                continue
            top = None
            if o.get("intr_rate2") and float(o["intr_rate2"]) > float(rate):  # 우대는 상한 표기만
                top = calc.calc_maturity(product_type="saving", intr_rate=o["intr_rate2"], save_trm=n,
                                         rate_type=rtype, monthly=m, rsrv_type="S")["data"]["after_tax_total"]
            oks.append({"save_trm": n, "intr_rate": rate, "intr_rate2": o.get("intr_rate2"),
                        "rate_type": rtype, "rsrv_type": "S", "monthly": m,
                        "principal": r["principal"], "interest_after_tax": r["interest_after_tax"],
                        "after_tax_total": r["after_tax_total"], "max_after_tax_total": top})
        if not oks:
            if fails:
                prio = ["LIMIT_EXCEEDED", "SHORT_OF_GOAL", "NO_RATE", "FREE_RSRV"]
                code, msg = sorted(fails, key=lambda f: prio.index(f[0]))[0]
                exclude(name, code, msg)
            continue
        if pt == "deposit":
            best = max(oks, key=lambda x: float(x["intr_rate"]))
        elif mode == "required_monthly":
            best = min(oks, key=lambda x: (x["monthly"], -x["after_tax_total"]))
        elif mode == "min_term":
            best = min(oks, key=lambda x: (x["save_trm"], -x["after_tax_total"]))
        else:
            best = max(oks, key=lambda x: x["after_tax_total"])
        candidates.append({
            "fin_co_no": co, "fin_prdt_cd": cd, "kor_co_nm": _clean(base.get("kor_co_nm")),
            "fin_prdt_nm": _clean(base.get("fin_prdt_nm")), "join_way": base.get("join_way"),
            "max_limit": limit, "limit_verified": limit is not None,
            "join_warning": warn, "has_free_option": has_free,
            "term_adjusted": bool(trm) and best["save_trm"] != trm,
            "dcls_month": base.get("dcls_month"), **best})

    if pt == "deposit":
        candidates.sort(key=lambda x: -float(x["intr_rate"]))
    elif mode == "required_monthly":
        candidates.sort(key=lambda x: x["monthly"])
    elif mode == "min_term":
        candidates.sort(key=lambda x: (x["save_trm"], -x["after_tax_total"]))
    else:
        candidates.sort(key=lambda x: -x["after_tax_total"])
    bus.publish(sid, ev.TOOL_RESULT, node,
                {"tool": "get_product_detail", "ok": True, "error_code": None,
                 "result_count": n_ok, "cached": True}, int((time.time() - t0) * 1000))
    return candidates, excluded, counts


@traced("judge")
def judge(state: dict) -> dict:
    if state.get("fatal"):
        return {}
    sid, c = state["session_id"], state["conditions"]
    pt = c.get("product_type", "saving")
    entry = cache.get_product_entry(sid, pt)
    if entry is None:
        return {"candidates": [], "fatal": True}
    goal, trm, monthly = c.get("goal_amount"), c.get("save_trm"), c.get("monthly_capacity")
    wants_visit = bool(c.get("wants_visit") and c.get("region"))
    if pt == "deposit":
        mode = "deposit_lookup"
    elif goal and trm and monthly:
        mode = "check"
    elif goal and trm:
        mode = "required_monthly"
    elif trm and monthly:
        mode = "achievable"
    else:
        mode = "min_term"

    avail = sorted({int(o["save_trm"]) for opts in entry["options"].values() for o in opts})
    terms = _terms(trm, avail, extend=bool(state.get("extend_terms")),
                   all_terms=mode in ("min_term", "deposit_lookup"))

    candidates, excluded, counts = _evaluate(state, mode=mode, terms=terms)
    total = len(candidates)
    sugg = dict(state.get("suggestions", {}))
    if not candidates and mode == "min_term" and avail:
        # 기간을 말하지 않아 재계획(기간 고정 전략)을 쓸 수 없는 경우: 가장 긴 기간 기준으로 역산해 보여준다
        sugg.update(_suggest(sid, pt, max(avail), goal, monthly))
    return {"candidates": candidates[:MAX_CANDIDATES], "excluded": excluded, "excluded_counts": counts,
            "mode": mode, "suggestions": sugg, "tool_results": {**state.get("tool_results", {}),
                                           "judge": {"mode": mode, "candidate_total": total,
                                                     "terms": terms}}}


def route_after_judge(state: dict) -> str:
    c = state.get("conditions", {})
    codes = {f["code"] for f in state.get("tool_failures", [])}
    blocked = any(ToolError(code) in NO_REPLAN for code in codes if code in ToolError.__members__)
    if (not state.get("fatal") and not state.get("candidates") and not blocked
            and state.get("replan_count", 0) < MAX_REPLAN
            and c.get("product_type", "saving") == "saving"
            and c.get("goal_amount") and c.get("save_trm") and c.get("monthly_capacity")):
        return "replan"
    return "respond"


def _best_option(sid: str, pt: str, trm: int):
    """캐시에서 희망 기간(없으면 가장 가까운 기간)의 최고 기본금리 정액 옵션을 찾는다."""
    entry = cache.get_product_entry(sid, pt)
    best = None
    for key, opts in (entry or {"options": {}})["options"].items():
        for o in opts:
            if str(o.get("rsrv_type")) == "F" or not o.get("intr_rate"):
                continue
            rank = (abs(int(o["save_trm"]) - trm), -float(o["intr_rate"]))
            if best is None or rank < best[0]:
                best = (rank, o, key)
    if best is None:
        return None
    _, o, key = best
    b = entry["base"][key]
    return o, _clean(f"{b.get('kor_co_nm')} {b.get('fin_prdt_nm')}")


def _suggest(sid: str, pt: str, trm: int, goal: int | None, monthly: int | None) -> dict:
    """캐시만 써서 필요 월 납입액·달성 가능 금액을 역산한다 (외부 호출 0회)."""
    found = _best_option(sid, pt, trm)
    if not found:
        return {}
    o, name = found
    n, rtype = int(o["save_trm"]), str(o.get("intr_rate_type") or "S")
    basis = f"{name} 기본금리 {float(o['intr_rate']):g}%"
    out = {}
    if goal:
        out["required_monthly"] = {"amount": calc.required_monthly(goal, o["intr_rate"], n, rtype),
                                   "trm": n, "basis": basis}
    if monthly:
        out["achievable_goal"] = {"amount": calc.achievable_goal(monthly, o["intr_rate"], n, rtype),
                                  "trm": n, "basis": basis}
    return out


@traced("replan")
def replan(state: dict) -> dict:
    """후보 0건일 때만. 외부 호출 0회, 세션 캐시 안에서만 (F3009)."""
    sid, c = state["session_id"], state["conditions"]
    n = state.get("replan_count", 0) + 1
    trace = list(state.get("replan_trace", []))
    sugg = dict(state.get("suggestions", {}))
    out: dict = {"replan_count": n}
    pt = c.get("product_type", "saving")
    entry = cache.get_product_entry(sid, pt) or {"options": {}}
    avail = sorted({int(o["save_trm"]) for opts in entry["options"].values() for o in opts})
    if n == 1:
        strategy = "extend_term"
        trace.append(f"1차 재계획: 기간 확장 ({c['save_trm']}개월보다 긴 옵션, 캐시 사용·외부 호출 0회)")
        out["extend_terms"] = True
        longer = [t for t in avail if t > c["save_trm"]]
        if longer:  # 가장 길게 늘렸을 때 모을 수 있는 금액 (부족하면 응답에서 그 사실을 보여준다)
            ext = _suggest(sid, pt, max(longer), None, c["monthly_capacity"]).get("achievable_goal")
            if ext:
                sugg["extended"] = ext
    elif n == 2:
        strategy = "required_monthly"
        # 목표·기간은 그대로 두고 월 납입액을 올리는 조정안: 실제 상품별로 다시 계산한다 (캐시만 사용)
        terms = _terms(c["save_trm"], avail, extend=False, all_terms=False)
        alts, _, _ = _evaluate(state, mode="required_monthly", terms=terms, node="replan")
        out["alternatives"] = alts[:3]
        if alts:
            a = alts[0]
            sugg["required_monthly"] = {"amount": a["monthly"], "trm": a["save_trm"],
                                        "basis": f"{a['kor_co_nm']} {a['fin_prdt_nm']} 기본금리 {float(a['intr_rate']):g}%"}
        else:
            sugg.update({k: v for k, v in _suggest(sid, pt, c["save_trm"], c["goal_amount"], None).items()})
        trace.append("2차 재계획: 목표·기간을 지키는 데 필요한 월 납입액 역산 (캐시 사용)")
    else:
        strategy = "achievable_goal"
        found = _best_option(sid, c.get("product_type", "saving"), c["save_trm"])
        if found:
            o, name = found
            got = calc.achievable_goal(c["monthly_capacity"], o["intr_rate"], int(o["save_trm"]),
                                       str(o.get("intr_rate_type") or "S"))
            sugg["achievable_goal"] = {"amount": got, "trm": int(o["save_trm"]),
                                       "basis": f"{name} 기본금리 {float(o['intr_rate']):g}%"}
        trace.append("3차 재계획: 현재 월 납입 여력으로 달성 가능한 금액 역산 (캐시 사용)")
    bus.publish(sid, ev.REPLAN, "replan", {"attempt": n, "strategy": strategy, "trigger_code": "NO_RESULT"})
    out.update({"replan_trace": trace, "suggestions": sugg})
    return out


def route_after_clarify(state: dict) -> str:
    if state.get("fatal") or state.get("needs_clarification") or state.get("intent") in TOOLLESS:
        return "respond"
    return "plan"


def route_after_analyze(state: dict) -> str:
    return "respond" if state.get("fatal") else "clarify"


def route_after_execute(state: dict) -> str:
    return "respond" if state.get("fatal") else "judge"


@traced("respond")
def respond(state: dict) -> dict:
    sid, c = state["session_id"], state.get("conditions", {})
    intent = state.get("intent")
    cands = [dict(x) for x in state.get("candidates", [])]
    failures = list(state.get("tool_failures", []))
    alts: list[dict] = []
    reply = None

    if state.get("needs_clarification"):
        reply = finalize(compose_reply(state, kind="clarify"))
    elif intent in TOOLLESS and not state.get("fatal"):
        if intent == "confirm":
            body = ("마음에 드는 상품 카드의 '이 계획 저장' 버튼을 누르시면 계획이 저장됩니다. "
                    "저장 전에 방문 날짜와 시각을 한 번 더 확인해 주세요.")
        else:
            try:
                body = llm.answer_general(state["message"])
            except Exception as e:  # noqa: BLE001
                bus.publish(sid, ev.ERROR, "respond", {"code": "LLM_FAILED", "message": type(e).__name__})
                body = "지금은 답변을 만들지 못했습니다. 잠시 후 다시 시도해 주세요."
        reply = finalize(body)
    elif state.get("fatal"):
        reply = finalize(compose_reply(state, kind="failure"))
    else:
        alts = [dict(x) for x in state.get("alternatives", [])] if not cands else []
        targets = cands[:3] or alts[:3]   # 후보가 없으면 조정안에 지점을 붙인다
        if c.get("wants_visit") and c.get("region"):  # 영업점 가입 가능한 상위 후보에만 지점을 붙인다
            st = {**state, "_node": "respond"}
            seen: dict[str, dict] = {}
            for cand in targets:
                bank = cand["kor_co_nm"]
                if bank not in seen:
                    res = run_tool(st, "search_bank_branches", {"region": c["region"], "bank_name": bank})
                    if res["ok"]:
                        seen[bank] = {"branch": res["data"]["branches"][0]}
                    else:
                        failures.append(_failure("search_bank_branches", res))
                        seen[bank] = {"branch_error": res["error"]["message"],
                                      "branch_code": res["error"]["code"]}
                cand.update(seen[bank])
        # spcl_cnd 원문은 상태·메모리에 두지 않고, 표시하는 이 시점에만 캐시에서 읽는다 (규칙 2·19)
        entry = cache.get_product_entry(sid, c.get("product_type", "saving")) or {"base": {}}

        def with_spcl(items):
            return [{**x, "spcl_cnd": (entry["base"].get((x["fin_co_no"], x["fin_prdt_cd"])) or {}).get("spcl_cnd")}
                    for x in items]
        st2 = {**state, "candidates": with_spcl(cands), "alternatives": with_spcl(alts), "tool_failures": failures}
        reply = finalize(compose_reply(st2, kind="result"), state.get("dcls_month"))

    memory.save(sid, conditions=c, intent=intent or "plan", replan_count=state.get("replan_count", 0),
                selected=[{k: x.get(k) for k in ("fin_co_no", "fin_prdt_cd", "kor_co_nm", "fin_prdt_nm",
                                                 "intr_rate", "after_tax_total")} for x in cands[:3]] or None,
                suggestions=state.get("suggestions"),
                last_proposal={"plan_date": c.get("plan_date"), "start_time": c.get("start_time"),
                               "region": c.get("region")}  # 카카오 지점 결과는 메모리에도 남기지 않는다
                if cands else None)
    return {"final_reply": reply, "candidates": cands, "tool_failures": failures,
            "alternatives": alts}
