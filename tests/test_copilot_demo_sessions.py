"""Hilos de Copilot creados con datos de demo, con Gamma en modo real (GUA-20261105-12).

Decisión del propietario (2026-12-02): en modo real esos hilos no se listan, no se abren y
no se continúan, porque una respuesta con datos reales no debe apoyarse en evidencia de demo.
En modo demo se siguen viendo todos.
"""

from __future__ import annotations

import json
from datetime import datetime

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.application.runtime import build_runtime
from src.models.copilot import CopilotResearchCardResult, CopilotSourceRef, ResearchCard
from src.services.copilot_store import DEMO_SESSION_HIDDEN_MESSAGE, CopilotStore


def _result(*, provider: str = "stub", source_provider: str = "gamma") -> CopilotResearchCardResult:
    return CopilotResearchCardResult(
        domain="macro",
        current_tab="macro",
        status="ready",
        provider=provider,
        model="stub-model",
        response_id="resp_demo_sessions",
        card=ResearchCard(
            title="Rates read",
            hypothesis="H",
            rationale="R",
            required_data=[],
            proposed_test="T",
            confounders=[],
            next_steps=[],
            caveats=[],
            source_backed_claims=[],
            inferred_claims=[],
        ),
        sources=[
            CopilotSourceRef(
                source_id="macro.snapshot",
                label="Macro snapshot",
                kind="workspace",
                provider=source_provider,
                origin="gamma.macro",
                retrieved_at=datetime(2026, 12, 2, 9, 0, 0),
            )
        ],
    )


def _record(store: CopilotStore, *, session_id: str | None = None, **result_options) -> str:
    session, _snapshot, _turn = store.record_turn(
        session_id=session_id,
        title=None,
        domain="macro",
        current_tab="macro",
        workspace_mode="research",
        prompt="What is the front end pricing?",
        context_fingerprint="fp_demo_sessions",
        context_summary={},
        result=_result(**result_options),
    )
    return session.session_id


def test_sessions_keep_the_data_mode_they_were_created_in(tmp_path):
    demo = CopilotStore(base_dir=tmp_path / "copilot", data_mode="demo")
    demo_id = _record(demo)
    blank = demo.create_session(title="Blank demo chat")

    live = CopilotStore(base_dir=tmp_path / "copilot", data_mode="live")
    live_id = _record(live)

    stored = json.loads((tmp_path / "copilot" / "sessions" / f"{demo_id}.json").read_text(encoding="utf-8"))
    assert stored["data_mode"] == "demo"
    assert live.get_session(blank.session_id).data_mode == "demo"
    assert live.get_session(live_id).data_mode == "live"

    # Renombrar, archivar, restaurar o seguir conversando no cambia el modo de origen.
    demo.rename_session(demo_id, title="Renamed")
    demo.archive_session(demo_id)
    demo.restore_session(demo_id)
    _record(demo, session_id=demo_id)
    assert demo.get_session(demo_id).data_mode == "demo"


def test_live_mode_lists_no_demo_thread_and_demo_mode_lists_both(tmp_path):
    demo = CopilotStore(base_dir=tmp_path / "copilot", data_mode="demo")
    demo_id = _record(demo)
    live = CopilotStore(base_dir=tmp_path / "copilot", data_mode="live")
    live_id = _record(live)

    assert [session.session_id for session in live.list_sessions(include_archived=True)] == [live_id]
    assert live.session_hidden_in_current_mode(demo_id) is True
    assert live.session_hidden_in_current_mode(live_id) is False
    assert {session.session_id for session in demo.list_sessions()} == {demo_id, live_id}
    assert demo.session_hidden_in_current_mode(demo_id) is False


def test_older_threads_without_a_mode_are_hidden_only_with_demo_evidence(tmp_path):
    # Hilos anteriores al campo: se escriben sin modo y se infiere de sus turnos.
    legacy = CopilotStore(base_dir=tmp_path / "copilot")
    mock_provider_id = _record(legacy, provider="mock")
    mock_source_id = _record(legacy, source_provider="mock")
    unknown_id = _record(legacy)
    for session_id in (mock_provider_id, mock_source_id, unknown_id):
        assert legacy.get_session(session_id).data_mode is None

    live = CopilotStore(base_dir=tmp_path / "copilot", data_mode="live")

    assert [session.session_id for session in live.list_sessions()] == [unknown_id]
    assert live.effective_data_mode(live.get_session(mock_provider_id)) == "demo"
    assert live.effective_data_mode(live.get_session(unknown_id)) is None


def test_live_routes_neither_open_nor_continue_a_demo_thread(tmp_path):
    runtime = build_runtime(
        mock_mode=True,
        cache_dir=tmp_path / "cache",
        history_dir=tmp_path / "data",
        sample_data_dir="sample_data",
    )
    try:
        demo_id = _record(runtime.copilot_store)
        assert runtime.copilot_store.data_mode == "demo"
        # Mismo directorio de datos, Gamma reiniciado en modo real.
        live_store = CopilotStore(base_dir=tmp_path / "data" / "copilot", data_mode="live")
        runtime.copilot_store = live_store
        runtime.copilot_service.store = live_store
        live_id = _record(live_store)
        client = TestClient(create_app(runtime))

        listed = client.get("/copilot/sessions")
        assert listed.status_code == 200
        assert [row["session_id"] for row in listed.json()] == [live_id]
        assert listed.json()[0]["data_mode"] == "live"

        opened = client.get(f"/copilot/sessions/{demo_id}")
        assert opened.status_code == 404
        assert opened.json()["detail"] == DEMO_SESSION_HIDDEN_MESSAGE

        follow_up = client.post(
            "/copilot/research-card",
            json={
                "domain": "macro",
                "prompt": "And now with live data?",
                "user_session_id": demo_id,
                "context": {"current_tab": "macro", "workspace_mode": "research"},
            },
        )
        assert follow_up.status_code == 409
        assert follow_up.json() == {"detail": DEMO_SESSION_HIDDEN_MESSAGE, "code": "copilot_session_demo_only"}
        # El turno rechazado no llega al hilo de demo.
        assert len(live_store.list_turns(demo_id)) == 1

        assert client.get(f"/copilot/sessions/{live_id}").status_code == 200
    finally:
        runtime.shutdown()
