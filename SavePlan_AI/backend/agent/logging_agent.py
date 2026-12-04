"""로깅 서브 Agent (설계서 §6.3, F3013).

이벤트를 구독해 세션 단위 실행 로그로 그대로 저장한다.
이 파일에서는 LLM 라이브러리를 사용하지 않는다. 발생한 사실을 가공 없이 남긴다.
저장에 실패해도 대화는 정상 동작해야 하므로 예외를 삼키고 경고만 남긴다.
"""
import logging

from ..db import repository

logger = logging.getLogger("saveplan.logging_agent")


class LoggingAgent:
    def __call__(self, event: dict) -> None:
        try:
            repository.insert_execution_log(event)
        except Exception:  # noqa: BLE001
            logger.warning("execution log persist failed", exc_info=True)
