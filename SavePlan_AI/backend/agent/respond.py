"""최종 응답의 단일 출구 (설계서 §3.5, F3011).

모든 응답(되묻기, 재계획 상한 도달, Tool 실패 안내 포함)은 finalize()를 통과한다.
면책 문구를 LLM 프롬프트에 맡기지 않는다 (규칙 18).
"""

DISCLAIMER_LOOKUP = (
    "\n\n---\n"
    "※ 본 안내는 금융감독원 금융상품통합비교공시 자료({dcls_month} 공시)를 조회한 결과이며, "
    "금융·투자·재무 전문가의 조언을 대신하지 않습니다. "
    "실제 적용 금리·한도·가입 조건 및 영업시간은 해당 금융회사에서 반드시 확인하십시오."
)

# 상품 조회를 하지 않은 응답(되묻기·개념 설명·안내)에는 '조회한 결과'라고 쓰지 않는다
DISCLAIMER_GENERAL = (
    "\n\n---\n"
    "※ 본 안내는 일반적인 설명이며 금융·투자·재무 전문가의 조언을 대신하지 않습니다. "
    "실제 금리·한도·가입 조건은 해당 금융회사에서 반드시 확인하십시오."
)


def finalize(body: str, dcls_month: str | None = None) -> str:
    if dcls_month:
        return body.rstrip() + DISCLAIMER_LOOKUP.format(dcls_month=dcls_month)
    return body.rstrip() + DISCLAIMER_GENERAL


# ---------------------------------------------------------------- 응답 본문 조립
# 숫자·상품 정보는 코드가 직접 조립한다. LLM이 값을 지어낼 여지를 두지 않는다.
LABELS = {"goal_amount": "목표 금액", "save_trm": "저축 기간", "monthly_capacity": "월 납입 여력"}
NUM = "①②③④⑤⑥⑦⑧⑨⑩"
RATE_TYPE = {"S": "단리", "M": "월복리"}


def _won(n) -> str:
    return f"{int(n):,}원"


def _manwon(n) -> str:
    n = int(n)
    return f"{n // 10000:,}만원" if n % 10000 == 0 else f"{n:,}원"


def _trm(n: int) -> str:
    return f"{n // 12}년" if n % 12 == 0 and n >= 12 else f"{n}개월"


def _header(c: dict, dcls: str | None) -> list[str]:
    parts = []
    if c.get("goal_amount"):
        parts.append(f"목표 {_manwon(c['goal_amount'])}")
    if c.get("save_trm"):
        parts.append(f"기간 {c['save_trm']}개월")
    if c.get("monthly_capacity"):
        parts.append(f"월 납입 여력 {_manwon(c['monthly_capacity'])}")
    lines = ["💰 " + " | ".join(parts)] if parts else []
    if dcls:
        lines.append(f"📅 기준: {dcls[:4]}년 {int(dcls[4:6])}월 공시 (실제 창구 적용 금리와 다를 수 있습니다)")
    return lines


def _candidate_lines(i: int, x: dict, c: dict, mode: str, label: str = "✅ 조건 충족") -> list[str]:
    head = f"{NUM[i]} {x['kor_co_nm']} {x['fin_prdt_nm']}  {label}"
    rtype = RATE_TYPE.get(x["rate_type"], x["rate_type"])
    if mode == "deposit_lookup":
        lines = [head, f"   기본금리 {float(x['intr_rate']):g}% ({rtype}) · {x['save_trm']}개월 "
                       "(예치 원금이 정해지지 않아 세후 수령액은 계산하지 않았습니다)"]
    else:
        lines = [head, f"   기본금리 {float(x['intr_rate']):g}% ({rtype}·정액적립식) · "
                       f"{x['save_trm']}개월 · 월 {_won(x['monthly'])}"]
        lines.append(f"   → 원금 {_won(x['principal'])} + 세후이자 약 {_won(x['interest_after_tax'])} "
                     f"= 세후 약 {_won(x['after_tax_total'])} (기본금리 기준)")
        if mode == "required_monthly":
            lines.append("   ※ 목표 달성에 필요한 월 납입액입니다 (월 납입 여력과 비교해 조정이 필요한지 확인해 주세요)")
        if mode == "min_term":
            lines.append("   ※ 목표 금액을 달성하는 가장 짧은 기간의 옵션입니다")
    if x.get("term_adjusted"):
        lines.append(f"   ⚠️ 희망 기간({c.get('save_trm')}개월)과 다른 {x['save_trm']}개월 옵션입니다")
    top = x.get("intr_rate2")
    if top and float(top) > float(x["intr_rate"]):
        lines.append(f"   ⚠️ 최고 우대금리 {float(top):g}%는 우대조건을 모두 충족할 때만 적용됩니다. "
                     "충족 여부를 확인할 수 없어 기본금리로 계산했습니다.")
        if x.get("max_after_tax_total"):
            lines.append(f"      (모두 충족 시 최대 약 {_won(x['max_after_tax_total'])})")
    if x.get("spcl_cnd") and x["spcl_cnd"].strip() != "해당사항 없음":
        lines.append(f"   📝 우대조건 원문: {x['spcl_cnd']}")
    if x.get("join_warning"):
        lines.append(f"   ⚠️ {x['join_warning']}")
    limit = f"월 납입 한도 {_won(x['max_limit'])}" if x.get("limit_verified") else "한도 미공시, 창구 확인 필요"
    lines.append(f"   🏢 가입방법: {x.get('join_way') or '미공시'} | {limit} (월 납입 한도로 해석)")
    if x.get("has_free_option"):
        lines.append("   ℹ️ 이 상품에는 자유적립식 옵션도 있으나 정액 기준 계산에서 제외했습니다")
    if x.get("branch"):
        b = x["branch"]
        phone = f" · {b['phone_label']} {b['phone']}" if b.get("phone") else ""
        lines.append(f"   📍 {b['place_name']} · {b['road_address_name']}{phone} [카카오맵 {b['place_url']}]")
    elif x.get("branch_error"):
        lines.append(f"   📍 지점 정보: {x['branch_error']}")
    return lines


def compose_reply(state: dict, kind: str) -> str:
    c = state.get("conditions", {})
    if kind == "clarify":
        if state.get("analysis_failed"):
            return "요청을 이해하지 못했습니다. 목표 금액, 저축 기간, 월 납입 여력을 알려주시겠어요?"
        miss = [LABELS[k] for k in state.get("needs_clarification", [])]
        have = _header(c, None)
        text = "계획을 세우려면 목표 금액, 저축 기간, 월 납입 여력 중 최소 2가지가 필요합니다.\n"
        if have:
            text += "\n".join(have) + "\n"
        return text + f"아직 알려주지 않으신 항목: {', '.join(miss)}. 알려주시면 이어서 조회하겠습니다."

    failures = state.get("tool_failures", [])
    if kind == "failure":
        msgs = list(dict.fromkeys(f["message"] for f in failures)) or ["처리 중 문제가 발생했습니다."]
        return "상품을 조회하지 못했습니다.\n" + "\n".join(f"- {m}" for m in msgs)

    mode = state.get("mode", "check")
    cands = state.get("candidates", [])
    lines = _header(c, state.get("dcls_month"))
    meta = state.get("tool_results", {}).get("search_saving_products", {})
    if meta.get("estimated_reason"):
        lines.append(f"ℹ️ {meta['estimated_reason']}")

    if cands:
        lines.append("")
        lines.append(f"조건에 맞는 상품 조회 결과 {len(cands)}건 (세후·기본금리 기준, 금액 앞의 '약'은 근사치)")
        for t in state.get("replan_trace", []):
            lines.append(f"🔄 {t}")
        for i, x in enumerate(cands[:3]):
            lines.append("")
            lines += _candidate_lines(i, x, c, mode)
    else:
        lines.append("")
        goal, trm, monthly = c.get("goal_amount"), c.get("save_trm"), c.get("monthly_capacity")
        lines.append("요청하신 조건 그대로는 목표를 달성하는 상품이 없습니다.")
        if goal and trm and monthly and monthly * trm < goal:  # 왜 불가능한지 숫자로 먼저 보여준다
            lines.append(f"→ 월 {_manwon(monthly)} × {trm}개월 = 원금 {_manwon(monthly * trm)}이라, "
                         f"이자를 더해도 목표 {_manwon(goal)}에 미치지 못합니다.")
        if mode == "min_term":
            lines.append("→ 저축 기간을 말씀하지 않으셔서 공시된 모든 기간을 확인했지만, "
                         "가장 긴 기간으로도 목표에 도달하는 상품이 없습니다.")
        for t in state.get("replan_trace", []):
            lines.append(f"🔄 {t}")

        s = state.get("suggestions", {})
        alts = state.get("alternatives", [])
        if s or alts:
            lines.append("")
            lines.append("📌 이렇게 조정하면 가능합니다 (세후·기본금리 기준 역산)")
        if s.get("required_monthly") or alts:
            r = s.get("required_monthly") or {"amount": alts[0]["monthly"], "trm": alts[0]["save_trm"]}
            lines.append(f"[조정안 1] 기간은 그대로 두고 월 납입액을 늘리는 경우: 월 약 {_won(r['amount'])}부터 가능"
                         + (f" ({r['basis']} 기준)" if r.get("basis") and not alts else ""))
            for i, x in enumerate(alts[:3]):
                lines.append("")
                lines += _candidate_lines(i, x, c, "required_monthly", label="🔧 조정안")
            if alts:
                lines.append("")
        if s.get("extended"):
            e = s["extended"]
            ok = goal and e["amount"] >= goal
            lines.append(f"[조정안 2] 기간을 {e['trm']}개월로 늘리는 경우: 월 {_won(monthly)}씩이면 세후 약 {_won(e['amount'])}"
                         + (" → 목표 달성" if ok else f" → 목표에 약 {_won(goal - e['amount'])} 부족") if goal else "")
        if s.get("achievable_goal"):
            g = s["achievable_goal"]
            lines.append(f"[조정안 3] 목표를 낮추는 경우: 지금 여력(월 {_won(monthly)})으로 {g['trm']}개월이면 "
                         f"세후 약 {_won(g['amount'])}까지 모을 수 있습니다 ({g['basis']} 기준)")
        if state.get("replan_count", 0) >= 3:
            lines.append("")
            lines.append("재계획 상한(3회)까지 조정해 보았습니다. 목표 금액 / 기간 / 월 납입액 중 "
                         "어느 것을 조정할 수 있는지 알려주세요. 조정안 카드는 바로 저장할 수도 있습니다.")
        elif mode == "min_term":
            lines.append("목표 금액 / 저축 기간 / 월 납입액 중 어느 것을 조정할 수 있는지 알려주세요.")

    # 제외한 후보와 사유 (F3011)
    counts = state.get("excluded_counts", {})
    if counts:
        names = {"GATE": "가입 자격·경로", "LIMIT_EXCEEDED": "월 납입 한도 초과",
                 "SHORT_OF_GOAL": "목표 금액 부족", "NO_RATE": "금리 미공시", "FREE_RSRV": "자유적립식"}
        lines.append("")
        lines.append("제외한 상품: " + ", ".join(f"{names.get(k, k)} {v}건" for k, v in counts.items()))
        for e in state.get("excluded", [])[:5]:
            lines.append(f"  ❌ {e['product']} → {e['reason']}")

    # 방문 일정 / 영업일 (F3008: 영업시간은 API가 주지 않으므로 지점 확인 안내만)
    biz = state.get("tool_results", {}).get("check_business_day")
    if biz:
        when = f"{biz['plan_date']}" + (f" {c['start_time']}" if c.get("start_time") else "")
        if biz["is_business_day"]:
            lines.append(f"\n🗓 방문 희망: {when} — 영업일입니다 (영업시간은 지점에 확인하세요)")
        else:
            alts = ", ".join(biz["alt_dates"])
            lines.append(f"\n🗓 방문 희망: {when} — {biz['reason']}이라 방문이 어렵습니다. 가까운 영업일: {alts}")
    for f in failures:
        if f["tool"] != "search_saving_products":
            lines.append(f"⚠️ {f['tool']} 조회 실패({f['code']}): {f['message']}")

    used = ["search_saving_products(" + str(meta.get("count", "?")) + "건)", "get_product_detail(캐시)"]
    if biz:
        used.append(f"check_business_day({biz['plan_date']})")
    if any(x.get("branch") or x.get("branch_error") for x in cands):
        used.append(f"search_bank_branches({c.get('region')})")
    lines.append("\n🔍 판단 근거: " + " → ".join(used))
    return "\n".join(lines)
