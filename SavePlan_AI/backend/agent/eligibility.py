"""사전 자격 게이트 (설계서 §3.2). 제약 판단 전에 제시해도 되는 상품인지 거른다."""


def gate(base: dict, wants_visit: bool) -> tuple[bool, str | None, str | None]:
    """(통과여부, 제외사유, 경고).

    join_deny=3(일부제한)은 제외하지 않고 join_member 원문과 함께 경고한다.
    서비스는 사용자의 자격 충족 여부를 판단하지 않는다.
    """
    deny = str(base.get("join_deny"))
    if deny == "2":
        return False, "서민전용 상품으로 가입 자격 확인이 필요해 제외했습니다.", None
    join_way = base.get("join_way") or ""
    if wants_visit and "영업점" not in join_way:
        return False, (f"영업점 방문 가입이 불가한 상품입니다 (가입방법: {join_way or '미공시'}). "
                       "지점 방문 일정과 묶지 않았습니다."), None
    warning = None
    if deny == "3":
        warning = f"가입 대상 제한이 있습니다. 가입대상 원문: {base.get('join_member') or '미공시'}"
    return True, None, warning
