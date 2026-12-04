from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app, raise_server_exceptions=False)


def _add_route(path, fn):
    """정적 파일 마운트('/')보다 앞에 오도록 테스트용 라우트를 추가한다."""
    app.add_api_route(path, fn, methods=["GET"])
    mount = next(r for r in app.router.routes if getattr(r, "name", None) == "frontend")
    app.router.routes.remove(mount)
    app.router.routes.append(mount)


def test_health_returns_only_booleans():
    r = client.get("/api/health")
    assert r.status_code == 200
    keys = r.json()["data"]["api_keys"]
    assert set(keys) == {"fss", "kakao", "holiday"}
    assert all(isinstance(v, bool) for v in keys.values())


def test_unhandled_error_hides_traceback():
    def boom():
        raise RuntimeError("secret-detail")

    _add_route("/api/_boom", boom)

    r = client.get("/api/_boom")
    assert r.status_code == 500
    assert r.json()["ok"] is False
    assert "secret-detail" not in r.text and "Traceback" not in r.text


def test_validation_error_uses_common_format():
    def num(n: int):
        return {"n": n}

    _add_route("/api/_num", num)

    r = client.get("/api/_num?n=abc")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_INPUT"
