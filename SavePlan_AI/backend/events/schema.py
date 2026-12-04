"""이벤트 종류와 비밀값 마스킹 (설계서 §6.1)."""
from typing import Any

NODE_ENTER = "NODE_ENTER"
NODE_EXIT = "NODE_EXIT"
TOOL_CALL = "TOOL_CALL"
TOOL_RESULT = "TOOL_RESULT"
LLM_DECISION = "LLM_DECISION"
REPLAN = "REPLAN"
ERROR = "ERROR"

EVENT_TYPES = {NODE_ENTER, NODE_EXIT, TOOL_CALL, TOOL_RESULT, LLM_DECISION, REPLAN, ERROR}

# 이벤트 payload에 담긴 이 이름의 값은 저장하기 전에 가린다 (NF3001/NF3002)
SECRET_KEYS = {"auth", "serviceKey", "servicekey", "authorization", "api_key", "apikey", "key"}


def mask_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("****" if str(k).lower() in {s.lower() for s in SECRET_KEYS} else mask_secrets(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_secrets(v) for v in obj]
    return obj
