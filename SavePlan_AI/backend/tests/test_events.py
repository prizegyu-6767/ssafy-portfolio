from pathlib import Path

import pytest

from backend.agent.logging_agent import LoggingAgent
from backend.db import repository
from backend.events.bus import EventBus


@pytest.fixture(autouse=True)
def _tmp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEPLAN_DB", str(tmp_path / "t.db"))


def test_publish_without_subscribers_is_fine():
    ev = EventBus().publish("s1", "NODE_ENTER", "analyze", {})
    assert ev["seq"] == 1


def test_subscriber_exception_does_not_propagate():
    bus = EventBus()
    bus.subscribe(lambda e: (_ for _ in ()).throw(RuntimeError("boom")))
    got = []
    bus.subscribe(got.append)  # 앞 구독자가 터져도 다음 구독자는 받는다
    bus.publish("s1", "NODE_ENTER", "analyze", {})
    assert len(got) == 1


def test_sessions_do_not_mix_and_seq_order():
    bus = EventBus()
    bus.subscribe(LoggingAgent())
    for i in range(3):
        bus.publish("A", "NODE_ENTER", "analyze", {"i": i})
    bus.publish("B", "NODE_ENTER", "plan", {})
    a = repository.get_session_events("A")
    assert [e["seq"] for e in a] == [1, 2, 3] and all(e["session_id"] == "A" for e in a)
    assert len(repository.get_session_events("B")) == 1
    assert {s["session_id"] for s in repository.list_sessions()} == {"A", "B"}
    assert repository.delete_session("A") == 3
    assert repository.get_session_events("A") == []


def test_tool_call_args_are_masked():
    bus = EventBus()
    bus.subscribe(LoggingAgent())
    bus.publish("S", "TOOL_CALL", "execute",
                {"tool": "x", "args": {"auth": "SECRET1", "serviceKey": "SECRET2",
                                       "Authorization": "KakaoAK SECRET3", "q": "판교"}})
    payload = repository.get_session_events("S")[0]["payload"]
    assert payload["args"]["q"] == "판교"
    assert "SECRET" not in str(payload)


def test_logging_failure_does_not_break_publish(monkeypatch):
    def broken(_event):
        raise OSError("disk full")
    monkeypatch.setattr(repository, "insert_execution_log", broken)
    bus = EventBus()
    bus.subscribe(LoggingAgent())
    bus.publish("S", "NODE_ENTER", "analyze", {})  # 예외 없이 끝나야 한다


def test_seq_conflict_appends_instead_of_overwriting():
    EventBus().publish("S", "NODE_ENTER", "a", {})
    bus1, bus2 = EventBus(), EventBus()  # 재시작 상황: seq가 다시 1부터
    bus1.subscribe(LoggingAgent())
    bus2.subscribe(LoggingAgent())
    bus1.publish("S", "NODE_ENTER", "a", {})
    bus2.publish("S", "NODE_EXIT", "a", {})
    assert [e["seq"] for e in repository.get_session_events("S")] == [1, 2]


def test_logging_agent_has_no_llm_imports():
    src = (Path(__file__).parents[1] / "agent" / "logging_agent.py").read_text(encoding="utf-8").lower()
    assert "openai" not in src and "langchain" not in src
