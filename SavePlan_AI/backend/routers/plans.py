"""계획 관리 API (F3015, F3016). 저장은 시간 겹침이 있어도 막지 않고 경고만 돌려준다."""
import os
from datetime import date

import requests
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..agent import calc
from ..agent.business_day import classify_day
from ..db import repository as repo
from ..tools.holiday import _Upstream, _month_holidays
from ..tools.registry import call_tool
from .models import Envelope, PlanIn, PlanUpdate

router = APIRouter(prefix="/api/plans", tags=["plans"])


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content={
        "ok": False, "error": {"code": "NO_RESULT", "message": "해당 계획을 찾지 못했습니다."}})


def _warnings(plan_date: str, start: str | None, end: str | None, exclude_id: int | None = None) -> dict:
    overlaps = repo.find_overlaps(plan_date, start, end, exclude_id)
    conflict = ({"message": f"같은 날짜에 시간이 겹치는 계획이 {len(overlaps)}건 있습니다.",
                 "conflicts": overlaps} if overlaps else None)
    return {"conflict_warning": conflict, "business_day_warning": _business_day_warning(plan_date)}


def _business_day_warning(plan_date: str) -> dict | None:
    """영업일이 아니면 경고. 공휴일 조회가 실패하면 주말만 판정한다(저장은 막지 않는다)."""
    try:
        d = date.fromisoformat(plan_date)
    except ValueError:
        return None
    holidays: dict[str, str] = {}
    key = os.getenv("DATA_GO_KR_KEY")
    if key:
        try:
            holidays = _month_holidays(d.year, d.month, key)
        except (_Upstream, requests.RequestException):
            holidays = {}
    is_biz, reason = classify_day(d, holidays)
    return None if is_biz else {"message": f"{plan_date}은 {reason}입니다. 영업점 방문이 어려울 수 있습니다."}


@router.get("", response_model=Envelope)
def list_plans():
    return {"ok": True, "data": {"plans": repo.list_plans()}}


@router.post("", response_model=Envelope)
def create_plan(plan: PlanIn):
    plan_id = repo.insert_plan(plan.model_dump())
    return {"ok": True, "data": {"plan_id": plan_id,
                                 **_warnings(plan.plan_date, plan.start_time, plan.end_time, plan_id)}}


@router.get("/{plan_id}", response_model=Envelope)
def get_plan(plan_id: int):
    plan = repo.get_plan(plan_id)
    return {"ok": True, "data": {"plan": plan}} if plan else _not_found()


def _recalc_total(plan: dict, monthly: int) -> int | None:
    """저장된 금리·기간·이자 방식 그대로, 바뀐 월 납입액으로 세후 수령액을 다시 계산한다.
    대화 화면과 같은 calc_maturity 를 써서 두 화면의 금액이 어긋나지 않게 한다."""
    r = calc.calc_maturity(product_type="saving", intr_rate=plan["applied_intr_rate"],
                           save_trm=plan["save_trm"], rate_type=plan["rate_type"] or "S",
                           monthly=monthly, rsrv_type=plan.get("rsrv_type") or "S")
    return r["data"]["after_tax_total"] if r["ok"] else None   # 계산 불가면 옛 값을 남기지 않는다


@router.put("/{plan_id}", response_model=Envelope)
def update_plan(plan_id: int, fields: PlanUpdate):
    plan = repo.get_plan(plan_id)
    if not plan:
        return _not_found()
    changes = fields.model_dump(exclude_unset=True)
    monthly = changes.get("monthly_amount")
    if monthly is not None and monthly != plan["monthly_amount"]:
        changes["expected_after_tax_total"] = _recalc_total(plan, monthly)
    repo.update_plan(plan_id, changes)
    plan = repo.get_plan(plan_id)
    return {"ok": True, "data": {"plan": plan, **_warnings(
        plan["plan_date"], plan["start_time"], plan["end_time"], plan_id)}}


@router.get("/{plan_id}/branches", response_model=Envelope)
def plan_branches(plan_id: int):
    """계획의 지역·은행으로 지점을 실시간 조회한다. 결과는 보여주기만 하고 저장하지 않는다."""
    plan = repo.get_plan(plan_id)
    if not plan:
        return _not_found()
    if not plan.get("region"):
        return {"ok": False, "error": {"code": "NO_RESULT",
                                       "message": "방문 지역이 없어 지점을 조회하지 않았습니다. 지역을 입력해 주세요."}}
    if "영업점" not in (plan.get("join_way") or ""):  # 규칙 11: 영업점 가입 불가 상품에 지점을 붙이지 않는다
        return {"ok": False, "error": {"code": "NO_RESULT",
                                       "message": "영업점에서 가입할 수 없는 상품이라 지점을 안내하지 않습니다."}}
    res = call_tool("search_bank_branches", {"region": plan["region"], "bank_name": plan["bank_name"]})
    if not res["ok"]:
        return {"ok": False, "error": res["error"]}
    return {"ok": True, "data": {"branches": res["data"]["branches"][:3],
                                 "source": "카카오 로컬 API 실시간 조회 (저장하지 않음)"}}


@router.delete("/{plan_id}", response_model=Envelope)
def delete_plan(plan_id: int):
    return {"ok": True} if repo.delete_plan(plan_id) else _not_found()
