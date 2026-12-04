"""모든 Tool의 공통 응답 형식 (설계서 §2.5).

성공: {"ok": True, "data": ..., "meta": ...}
실패: {"ok": False, "error": {"code", "message"}, "meta": ...}
Tool은 예외를 밖으로 던지지 않는다 -> tool_guard가 예외를 실패 응답으로 바꾼다.
"""
import functools
import logging
import time

import requests

from .errors import MESSAGES, ToolError

logger = logging.getLogger("saveplan.tools")


def ok(data, source: str, **meta) -> dict:
    base = {"source": source, "estimated": False, "estimated_reason": None,
            "cached": False, "elapsed_ms": 0}
    base.update(meta)
    return {"ok": True, "data": data, "meta": base}


def fail(code: ToolError, source: str, message: str | None = None, **meta) -> dict:
    m = {"source": source, "elapsed_ms": 0}
    m.update(meta)
    return {"ok": False,
            "error": {"code": code.value, "message": message or MESSAGES[code]},
            "meta": m}


def tool_guard(source: str):
    """예외를 밖으로 던지지 않고 실패 응답으로 바꾸며 elapsed_ms를 채운다 (NF3003)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            t0 = time.time()
            try:
                res = fn(*args, **kwargs)
            except (requests.Timeout, requests.ConnectionError):
                res = fail(ToolError.UPSTREAM_TIMEOUT, source)
            except Exception:  # noqa: BLE001 - 어떤 예외도 밖으로 내보내지 않는다
                logger.exception("tool %s failed", fn.__name__)  # 키는 로그에 남기지 않는다
                res = fail(ToolError.INVALID_INPUT, source)
            res["meta"]["elapsed_ms"] = int((time.time() - t0) * 1000)
            return res
        return wrapper
    return deco
