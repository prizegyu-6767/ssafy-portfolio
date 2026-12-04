"""EventBus (설계서 §6.2, F3012).

발행하는 쪽은 누가 구독하는지 모른다. 구독자가 없어도, 구독자가 예외를 던져도
메인 Agent는 영향받지 않는다 (규칙 21).
"""
import logging
import threading
from datetime import datetime, timezone

from .schema import mask_secrets

logger = logging.getLogger("saveplan.events")


class EventBus:
    def __init__(self) -> None:
        self._subscribers: list = []
        self._seq: dict[str, int] = {}
        self._lock = threading.Lock()

    def subscribe(self, handler) -> None:
        self._subscribers.append(handler)

    def unsubscribe_all(self) -> None:
        self._subscribers.clear()

    def publish(self, session_id: str, type_: str, node: str | None,
                payload: dict | None = None, elapsed_ms: int | None = None) -> dict:
        with self._lock:
            self._seq[session_id] = self._seq.get(session_id, 0) + 1
            seq = self._seq[session_id]
        event = {
            "session_id": session_id, "seq": seq,
            "ts": datetime.now(timezone.utc).isoformat(),
            "type": type_, "node": node,
            "payload": mask_secrets(payload or {}), "elapsed_ms": elapsed_ms,
        }
        for handler in list(self._subscribers):
            try:
                handler(event)
            except Exception:  # noqa: BLE001 - 구독자 예외는 메인 Agent에 전파하지 않는다
                logger.warning("event subscriber failed", exc_info=True)
        return event


bus = EventBus()
