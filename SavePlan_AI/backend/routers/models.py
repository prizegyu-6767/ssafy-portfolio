"""요청·응답 Pydantic 모델 (F3017)."""
from typing import Any, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    message: str = Field(..., min_length=1, max_length=2000)


class PlanIn(BaseModel):
    goal_amount: int = Field(..., ge=0)
    save_trm: int = Field(..., ge=1)
    monthly_amount: int = Field(..., ge=0)
    fin_co_no: str
    fin_prdt_cd: str
    bank_name: str
    product_name: str
    applied_intr_rate: float
    max_intr_rate: Optional[float] = None
    rate_type: str
    rsrv_type: Optional[str] = None
    dcls_month: str
    join_way: Optional[str] = None
    expected_after_tax_total: int
    plan_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")  # 날짜는 필수 (F3015)
    start_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    end_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    # 사용자가 말한 방문 지역. 카카오 지점 정보는 받지도 저장하지도 않는다 (카카오맵 이용 정책)
    region: Optional[str] = Field(None, max_length=50)


class PlanUpdate(BaseModel):
    """수정 가능한 핵심 값만 받는다 (F3016)."""
    monthly_amount: Optional[int] = Field(None, ge=0)
    plan_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    end_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    region: Optional[str] = Field(None, max_length=50)


class Envelope(BaseModel):
    ok: bool
    data: Optional[Any] = None
    error: Optional[dict] = None
