"""Admin routes (/ingest, /ingest/status, /admin/reload) and main.load_state.

No real data, model or pipeline is used: they are replaced with small fakes.
"""
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config
import main
from routes import admin

KEY = "test-secret-key"
H = {"X-Admin-Key": KEY}


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(config, "ADMIN_KEY", KEY)
    app = FastAPI()
    app.include_router(admin.router)
    app.state.reload_lock = threading.Lock()
    app.state.ingest_lock = threading.Lock()
    app.state.ingest = admin.new_ingest_state()
    app.state.reload_calls = 0

    def fake_load_state():
        app.state.reload_calls += 1
        return {"grs": 3, "pages": 9}

    app.state.load_state = fake_load_state
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


# ---------------------------------------------------------------- the secret header
@pytest.mark.parametrize("method,url", [("post", "/admin/reload"), ("post", "/ingest"), ("get", "/ingest/status")])
def test_routes_need_the_key(client, method, url):
    assert getattr(client, method)(url).status_code == 401
    assert getattr(client, method)(url, headers={"X-Admin-Key": "wrong"}).status_code == 401


def test_routes_are_off_when_no_key_is_configured(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_KEY", "")
    assert client.post("/admin/reload", headers=H).status_code == 503
    assert client.post("/admin/reload", headers={"X-Admin-Key": ""}).status_code == 503


# ---------------------------------------------------------------- reload
def test_reload_calls_load_state(client, app):
    r = client.post("/admin/reload", headers=H)
    assert r.status_code == 200
    assert r.json()["grs"] == 3 and r.json()["pages"] == 9
    assert app.state.reload_calls == 1


def test_failed_reload_gives_500_and_frees_the_lock(client, app):
    def boom():
        raise ValueError("corrupt index")

    app.state.load_state = boom
    r = client.post("/admin/reload", headers=H)
    assert r.status_code == 500 and "old data is still being served" in r.json()["detail"]
    assert not app.state.reload_lock.locked()


def test_reload_refused_while_another_reload_runs(client, app):
    app.state.reload_lock.acquire()
    assert client.post("/admin/reload", headers=H).status_code == 409


# ---------------------------------------------------------------- ingest
def test_ingest_runs_and_status_shows_result(client, app, monkeypatch):
    seen = {}

    def fake_run_once(**kw):
        seen.update(kw)
        return {"status": "ok", "counts": {"done": 2}}

    monkeypatch.setattr(admin, "run_once", fake_run_once)
    r = client.post("/ingest?limit=5&retry_failed=true", headers=H)
    assert r.status_code == 202 and r.json()["status"] == "started"
    assert seen == {"limit": 5, "retry_failed": True}
    st = client.get("/ingest/status", headers=H).json()
    assert st["running"] is False and st["error"] is None
    assert st["result"]["counts"] == {"done": 2}
    assert st["finished"] is not None
    assert app.state.reload_calls == 0                   # no reload unless asked


def test_ingest_refused_while_running(client, app):
    app.state.ingest["running"] = True
    assert client.post("/ingest", headers=H).status_code == 409


def test_ingest_crash_is_recorded_and_running_is_cleared(client, monkeypatch):
    def crash(**kw):
        raise RuntimeError("tesseract not found")

    monkeypatch.setattr(admin, "run_once", crash)
    assert client.post("/ingest", headers=H).status_code == 202
    st = client.get("/ingest/status", headers=H).json()
    assert st["running"] is False and "tesseract not found" in st["error"]


def test_ingest_with_reload_reloads_only_after_success(client, app, monkeypatch):
    monkeypatch.setattr(admin, "run_once", lambda **kw: {"status": "ok"})
    client.post("/ingest?reload=true", headers=H)
    assert app.state.reload_calls == 1

    monkeypatch.setattr(admin, "run_once", lambda **kw: {"status": "busy"})
    client.post("/ingest?reload=true", headers=H)
    assert app.state.reload_calls == 1                   # unchanged


# ---------------------------------------------------------------- main.load_state
class _Fake:
    def __init__(self, n):
        self.records = [{"gr_id": f"20000101000000{i:04d}", "subject": "x"} for i in range(n)]

    def __len__(self):
        return len(self.records)


def _patch_loaders(monkeypatch, grs_n=2, pages_n=5, grs_error=None):
    def grs_from_config():
        if grs_error:
            raise grs_error
        return _Fake(grs_n)

    monkeypatch.setattr(main.GrStore, "from_config", staticmethod(grs_from_config))
    monkeypatch.setattr(main.PageStore, "from_config", staticmethod(lambda: _Fake(pages_n)))
    monkeypatch.setattr(main, "load_summaries", lambda: {})
    monkeypatch.setattr(main, "build_llm_from_config", lambda: None)
    monkeypatch.setattr(main.Retriever, "from_config",
                        staticmethod(lambda **kwargs: SimpleNamespace(embedder="the-model")))
    monkeypatch.setattr(main, "AnswerPipeline", lambda *a, **kw: SimpleNamespace(args=a))


def test_load_state_puts_everything_on_app_state(monkeypatch):
    _patch_loaders(monkeypatch)
    app = FastAPI()
    counts = main.load_state(app)
    assert counts == {"grs": 2, "pages": 5}
    assert len(app.state.grs) == 2 or len(app.state.grs.records) == 2
    assert app.state.retriever.embedder == "the-model"
    assert app.state.pipeline is not None


def test_failed_load_state_keeps_the_old_data(monkeypatch):
    _patch_loaders(monkeypatch)
    app = FastAPI()
    main.load_state(app)
    old_pipeline, old_grs = app.state.pipeline, app.state.grs

    _patch_loaders(monkeypatch, grs_error=ValueError("half-written register"))
    with pytest.raises(ValueError):
        main.load_state(app)
    assert app.state.pipeline is old_pipeline and app.state.grs is old_grs