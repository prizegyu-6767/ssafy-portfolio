"""실행 로그 API — 조회(GET)와 삭제(DELETE)만 제공한다 (F3014).

PUT/PATCH 라우트는 일부러 만들지 않는다. 기록을 고칠 수 있으면 관찰의 의미가 사라진다.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..db import repository as repo
from .models import Envelope

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=Envelope)
def list_sessions():
    return {"ok": True, "data": {"sessions": repo.list_sessions()}}


@router.get("/{session_id}", response_model=Envelope)
def get_session(session_id: str):
    events = repo.get_session_events(session_id)
    if not events:
        return JSONResponse(status_code=404, content={
            "ok": False, "error": {"code": "NO_RESULT", "message": "해당 세션의 로그가 없습니다."}})
    return {"ok": True, "data": {"events": events}}


@router.delete("/{session_id}", response_model=Envelope)
def delete_session(session_id: str):
    repo.delete_session(session_id)
    return {"ok": True}
