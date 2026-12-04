"""FastAPI 앱 진입점: 라우터(chat·plans·logs), 전역 예외 핸들러, CORS, 프론트 정적 파일. (설계서 §8)"""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

load_dotenv()  # API 키는 .env에서만 읽는다 (NF3001)
from .agent.logging_agent import LoggingAgent  # noqa: E402
from .db import repository  # noqa: E402
from .events.bus import bus  # noqa: E402
from .routers import chat, logs, plans  # noqa: E402

logger = logging.getLogger("saveplan")

app = FastAPI(title="SavePlan AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    # 스택 트레이스는 서버 로그에만 남기고 응답에는 싣지 않는다 (NF3002)
    logger.exception("unhandled error: %s", request.url.path)
    return JSONResponse(status_code=500, content={
        "ok": False,
        "error": {"code": "INTERNAL",
                  "message": "처리 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요."},
    })


@app.exception_handler(RequestValidationError)
async def validation(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={
        "ok": False,
        "error": {"code": "INVALID_INPUT", "message": "입력 값을 확인해 주세요."},
    })


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    # 404·405·400 같은 HTTP 오류도 같은 형식으로 돌려준다 (내부 상세는 싣지 않는다)
    code = {404: "NO_RESULT", 405: "INVALID_INPUT"}.get(exc.status_code, "INVALID_INPUT")
    msg = {404: "요청한 경로를 찾지 못했습니다.", 405: "허용되지 않는 요청 방식입니다."}.get(
        exc.status_code, "요청을 처리하지 못했습니다. 입력 값을 확인해 주세요.")
    return JSONResponse(status_code=exc.status_code, content={
        "ok": False, "error": {"code": code, "message": msg}})


@app.get("/api/health")
def health():
    """키가 설정됐는지 true/false만 알려준다. 키 값은 절대 내보내지 않는다."""
    def has(name: str) -> bool:
        return bool(os.getenv(name))

    return {"ok": True, "data": {"api_keys": {
        "fss": has("FSS_API_KEY"),
        "kakao": has("KAKAO_REST_KEY"),
        "holiday": has("DATA_GO_KR_KEY"),
    }}}


app.include_router(chat.router)
app.include_router(plans.router)
app.include_router(logs.router)

repository.init_db()
# 로깅 Agent 연결. 이 한 줄을 주석 처리해도 대화는 정상 동작해야 한다 (명세서 4.3).
bus.subscribe(LoggingAgent())

# 프론트엔드 정적 파일 (반드시 API 라우터 등록 뒤에 마운트한다)
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
