"""Macro › Country Compare y Trade Partners como herramientas de Copilot (2026-12-14).

Las dos herramientas leen los servicios reales de Country Compare y Trade Partners sobre los
fixtures oficiales de sus propias suites (`RoutingFetcher`, `TradeFetcher`): nada toca la red.
Se comprueba el registro de solo lectura, la compacidad y la procedencia de las salidas, la
validación sin sustituciones, la exposición al Research Agent y al Operator (plan, contexto
adjunto de la vista visible, sin búsqueda SEC) y el contrato de la API para la selección visible.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from test_copilot import _build_test_client
from test_copilot_operator_attached_context import _MessageOnlyModel, _message, _operator_request
from test_macro_trade_partners import _service as _trade_service
from src.api.schemas.copilot import CopilotRequestContextModel
from src.application import copilot_macro_country_tools as tools
from src.application.copilot_operator_context import operator_attached_context
from src.application.research_action_registry import ResearchActionRegistry
from src.models.copilot import (
    CopilotContextBundle,
    CopilotOperatorPlan,
    CopilotOperatorPlanStep,
    CopilotRequestContext,
    CopilotResearchCardRequest,
    CopilotResearchCardResult,
    MacroCopilotContext,
    ResearchCard,
    ResearchClaim,
)
from src.services.openai_copilot_provider import MAX_OPERATOR_OBSERVATION_BYTES, OpenAIResponsesCopilotProvider


ALL_ECONOMIES = list(tools.COUNTRY_IDS)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMMA_COPILOT_OPERATOR_ORCHESTRATOR", "custom")
    client, runtime = _build_test_client(tmp_path)
    trade, fetcher = _trade_service(tmp_path / "official")
    macro = runtime.copilot_service.macro_service
    macro.trade_partner_service = trade
    macro.country_compare_service = trade.country_compare_service
    yield client, runtime, fetcher
    runtime.shutdown()


def _bundle() -> CopilotContextBundle:
    return CopilotContextBundle(domain="macro", current_tab="macro", summary_data={})


def _goods(runtime, **arguments):
    payload = {"reporter_id": "US", "partner_limit": None, "partner_code": None, "include_history": None, **arguments}
    return runtime.copilot_service._execute_tool(tools.GOODS_NETWORK_TOOL, payload, _bundle())


def _compare(runtime, **arguments):
    payload = {"country_ids": ["US", "JP", "DE", "CN"], "indicator_id": None, "weo_year": None,
               "include_history": None, **arguments}
    return runtime.copilot_service._execute_tool(tools.COUNTRY_COMPARE_TOOL, payload, _bundle())


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _keys(item)}
    return set()


# ── Registro ─────────────────────────────────────────────────────────────────


def test_both_tools_are_strict_automatic_read_only_macro_actions(app):
    _, runtime, _ = app
    service = runtime.copilot_service
    for name in tools.CROSS_COUNTRY_TOOLS:
        definition = service._tools[name]
        assert definition.domains == ("macro",)
        action = service.action_registry.authorize_automatic(name)
        assert action.read_only is True
        assert action.mutates_local_state is False
        assert action.requires_confirmation is False
        assert action.action_type == "read_context"
        spec = definition.to_openai_spec()
        assert spec["strict"] is True
        schema = spec["parameters"]
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
    # El registro rechaza por token las familias con capacidad de ejecución: "trade" incluido.
    with pytest.raises(ValueError, match="prohibited"):
        ResearchActionRegistry([replace(service._tools[tools.GOODS_NETWORK_TOOL], name="inspect_trade_network").to_action_definition()])
    # Pocas funciones por turno (guía oficial: menos de 20 al empezar un turno).
    assert len([tool for tool in service._tools.values() if "macro" in tool.domains]) < 20


def test_schemas_offer_only_supported_economies_and_indicators():
    compare = tools.country_compare_schema()["properties"]
    assert compare["country_ids"]["items"]["enum"] == list(tools.COUNTRY_IDS)
    assert compare["indicator_id"]["enum"][-1] is None and "policy_rate" in compare["indicator_id"]["enum"]
    goods = tools.goods_network_schema()["properties"]
    assert set(goods["reporter_id"]["enum"]) >= {"US", "EU", "CN", "WORLD"}
    assert goods["partner_limit"]["maximum"] == tools.MAX_PARTNER_LIMIT


# ── Trade Partners ───────────────────────────────────────────────────────────


def test_bilateral_detail_answers_what_changed_with_provenance_and_caveats(app):
    _, runtime, _ = app
    execution = _goods(runtime, partner_code="CHN")
    output = execution.output

    assert output["status"] == "ready"
    assert output["reporter"]["reporter_id"] == "US"
    assert output["window"] == {"start": "2025-09", "end": "2026-08", "label": "12 months to Aug 2026",
                                "prior_start": "2024-09", "prior_end": "2025-08"}
    detail = output["partner_detail"]
    assert detail["partner_code"] == "CHN" and detail["rank"] == 3
    # Fixture: China 9 → 12 exportados y 23 → 36 importados al mes (miles de millones de USD).
    assert (detail["exports"], detail["imports"], detail["total"]) == (108.0, 276.0, 384.0)
    assert detail["prior_window"] == {"exports": 144.0, "imports": 432.0, "total": 576.0, "balance": -288.0}
    assert detail["change_bn"] == {"exports": -36.0, "imports": -156.0, "total": -192.0}
    assert (detail["total_change_pct"], detail["exports_change_pct"], detail["imports_change_pct"]) == (-33.3, -25.0, -36.1)
    # Espejo: China declara 36 al mes exportados a EE. UU. frente a 23 importados según EE. UU.
    assert detail["mirror"]["partner_exports_vs_reporter_imports_pct"] == 56.5
    assert "does not adjust either side" in detail["mirror"]["reading"]
    assert {item["indicator_id"] for item in detail["partner_macro_context"]} >= {"policy_rate", "cpi_yoy"}
    assert detail["source_origin"] == "imf.imts:USA.XG_FOB_USD+MG_CIF_USD.CHN.M"

    caveats = " ".join(output["caveats"])
    for phrase in ("Goods only", "IMF staff estimates", "CIF", "FOB", "without adjusting either side",
                   "not the IMF's published world total", "China"):
        assert phrase in caveats, phrase
    assert output["totals"]["basis"] == "sum of country partners"
    assert {row["label"] for row in output["providers"]} >= {"IMF IMTS, as reported", "IMF IMTS, partner reports (mirror)"}
    assert all("url" not in row for row in output["providers"])

    # Compacto: sin las historias de 24 meses, valores redondeados.
    assert "history" not in _keys(output)
    assert len(json.dumps(output, default=str)) < 12_000
    source_ids = [source.source_id for source in execution.sources]
    assert source_ids[:2] == ["macro.trade_partners.us.2026-08", "macro.trade_partners.us.chn.2026-08"]
    assert all(source.navigation_tab == "macro" and source.navigation_mode == "trade_partners" for source in execution.sources)
    assert any(source.url and "api.imf.org" in source.url for source in execution.sources)
    assert execution.trace.tool_name == tools.GOODS_NETWORK_TOOL
    assert execution.trace.source_ids == source_ids


def test_monthly_history_only_when_asked(app):
    _, runtime, _ = app
    output = _goods(runtime, partner_code="CN", include_history=True).output
    history = output["partner_detail"]["history"]
    assert len(history) == 24 and history[-1] == {"period": "2026-08", "exports": 9.0, "imports": 23.0}
    assert output["totals"]["history"][-1]["period"] == "2026-08"


def test_network_lists_partners_and_reaches_a_partner_outside_the_list(app):
    _, runtime, _ = app
    network = _goods(runtime).output
    assert [row["partner_code"] for row in network["partners"]] == ["MEX", "CAN", "CHN", "VNM", "DEU"]
    assert network["partner_detail"] is None
    # Alemania tiene 10 meses en la ventana: se dice, y no hay variación con un año incompleto.
    germany = network["partners"][-1]
    assert germany["months_covered"] == 10 and "total_change_pct" not in germany

    limited = _goods(runtime, partner_limit=2, partner_code="VNM").output
    assert [row["partner_code"] for row in limited["partners"]] == ["MEX", "CAN"]
    assert limited["partner_detail"]["partner_code"] == "VNM"
    assert "ranks 4, outside the 2 partners listed" in limited["partner_detail"]["note"]


def test_goods_tool_fails_visibly_instead_of_substituting(app):
    _, runtime, _ = app
    missing = _goods(runtime, partner_code="JPN").output
    assert missing["status"] == "degraded" and missing["partner_detail"] is None
    assert any("Japan (JPN) is not among" in warning for warning in missing["warnings"])

    for arguments, message in (
        ({"reporter_id": "ZZ"}, "allowed enum"),
        ({"partner_code": "USA"}, "own trade partner"),
        ({"partner_code": "XQ"}, "not an ISO 3166 country code"),
        ({"reporter_id": "EU", "partner_code": "DEU"}, "extra-EU trade only"),
        ({"partner_limit": 21}, "above the maximum"),
    ):
        output = _goods(runtime, **arguments).output
        assert message in output["error"], (arguments, output)

    runtime.copilot_service.macro_service.trade_partner_service = None
    assert "not configured" in _goods(runtime).output["error"]


# ── Country Compare ──────────────────────────────────────────────────────────


def test_country_compare_returns_the_compact_matrix_with_caveats(app):
    _, runtime, _ = app
    execution = _compare(runtime)
    output = execution.output

    assert output["base_country_id"] == "US"
    assert output["country_ids"] == ["US", "JP", "DE", "CN"]
    assert output["weo_year"] == 2025 and output["weo_year_options"] == [2024, 2025, 2026, 2027]
    assert output["weo_edition"] == "World Economic Outlook (October 2026)"
    assert len(output["indicators"]) == len(tools.INDICATOR_IDS)
    policy = next(row for row in output["indicators"] if row["indicator_id"] == "policy_rate")
    assert policy["stats"]["base_rank"] == 1 and policy["stats"]["highest"] == "US"
    us = next(cell for cell in policy["cells"] if cell["country_id"] == "US")
    # Valor redondeado a los decimales del indicador; sin periodo cuando es el último de la columna.
    assert us == {"country_id": "US", "value": 4.12, "rank": 1}
    weo = next(row for row in output["indicators"] if row["indicator_id"] == "weo_gdp")
    assert weo["reference_year"] == "2025" and weo["is_projection"] is False
    assert any(cell.get("status") == "estimate" for cell in weo["cells"])
    caveats = " ".join(output["caveats"])
    assert "IMF WEO columns use 2025" in caveats and "selected basket only" in caveats
    assert all("url" not in row for row in output["providers"])
    assert execution.sources[0].source_id == "macro.country_compare.all.2025.US-JP-DE-CN"
    assert execution.sources[0].navigation_mode == "country_compare"
    assert len({source.source_id for source in execution.sources}) == len(execution.sources)


def test_country_compare_indicator_detail_with_history(app):
    _, runtime, _ = app
    output = _compare(runtime, indicator_id="policy_rate", weo_year=2026, include_history=True).output

    assert [row["indicator_id"] for row in output["indicators"]] == ["policy_rate"]
    row = output["indicators"][0]
    assert row["methodology"].startswith("BIS central bank policy rates")
    japan = next(cell for cell in row["cells"] if cell["country_id"] == "JP")
    assert japan["gap_to_base"] == -2.88 and japan["source_origin"] == "bis.ws_cbpol:M.JP"
    assert output["weo_year"] == 2026
    series = {item["country_id"]: item for item in output["history"]["series"]}
    assert set(series) == {"US", "JP", "DE", "CN"}
    assert all(len(item["points"]) <= tools.HISTORY_POINTS for item in series.values())


def test_country_compare_rejects_what_it_cannot_honour(app):
    _, runtime, _ = app
    year = _compare(runtime, weo_year=2019).output["error"]
    assert "2019 is not offered" in year and "2024, 2025, 2026, 2027" in year and "did not substitute" in year
    assert "needs indicator_id" in _compare(runtime, include_history=True).output["error"]
    assert "allowed enum" in _compare(runtime, country_ids=["US", "XX"]).output["error"]
    runtime.copilot_service.macro_service.country_compare_service = None
    assert "not configured" in _compare(runtime).output["error"]


def test_full_universe_fits_the_operator_observation_budget(app):
    _, runtime, _ = app
    output = _compare(runtime, country_ids=ALL_ECONOMIES).output
    rendered = json.dumps(output, default=str)
    assert len(rendered.encode("utf-8")) < MAX_OPERATOR_OBSERVATION_BYTES * 0.8
    assert OpenAIResponsesCopilotProvider._bounded_operator_observation(output) is output
    # La notas repetidas (proyección, estimación) no viajan en cada celda del modo compacto.
    notes = [cell.get("note", "") for row in output["indicators"] for cell in row["cells"]]
    assert not any("may be a staff estimate" in note for note in notes)


# ── Research Agent ───────────────────────────────────────────────────────────


class _AgentCallsGoodsTool:
    provider_name = "stub_agent"

    def __init__(self):
        self.tool_names: list[str] = []
        self.context: CopilotContextBundle | None = None

    def generate_research_card(self, *, request, context, tool_specs, execute_tool):
        self.tool_names = [spec["name"] for spec in tool_specs]
        self.context = context
        execution = execute_tool(tools.GOODS_NETWORK_TOOL, {
            "reporter_id": "US", "partner_limit": 5, "partner_code": "CHN", "include_history": None,
        }, context)
        detail = execution.output["partner_detail"]
        return CopilotResearchCardResult(
            domain=request.domain, current_tab=context.current_tab, status="ready", provider=self.provider_name,
            model="stub", response_id="resp_goods",
            card=ResearchCard(
                title="US–China goods trade",
                hypothesis="Goods trade with China fell over the last 12 months.",
                rationale=f"IMF IMTS shows a {detail['total_change_pct']}% change.",
                source_backed_claims=[ResearchClaim(claim="Goods trade fell.", evidence_refs=[execution.sources[1].source_id])],
            ),
            sources=[*context.sources, *execution.sources],
            tool_traces=[execution.trace],
        )


def test_research_agent_on_macro_sees_both_tools_and_the_visible_view(app):
    _, runtime, _ = app
    provider = _AgentCallsGoodsTool()
    runtime.copilot_service.provider = provider
    request = CopilotResearchCardRequest(
        domain="macro",
        prompt="Why did US–China goods trade fall this year?",
        role="research_agent",
        context=CopilotRequestContext(current_tab="macro", workspace_mode="research", macro=MacroCopilotContext(
            mode="trade_partners", trade_partners={"reporter_id": "US", "partner_count": 12, "pinned_partner_code": "CHN"})),
    )
    result = runtime.copilot_service.generate_research_card(request)

    assert result.status == "ready", result.message
    assert set(tools.CROSS_COUNTRY_TOOLS) <= set(provider.tool_names)
    assert provider.context.summary_data["visible_view"] == {"trade_partners": {
        "reporter_id": "US", "partner_count": 12, "pinned_partner_code": "CHN", "pinned_partner_name": "China"}}
    assert [trace.tool_name for trace in result.tool_traces] == [tools.GOODS_NETWORK_TOOL]
    assert "macro.trade_partners.us.chn.2026-08" in {source.source_id for source in result.sources}


# ── Research Operator ────────────────────────────────────────────────────────


def _forbid_sec_search(runtime) -> list[str]:
    calls: list[str] = []

    def search(query, *args, **kwargs):
        calls.append(str(query))
        return []

    runtime.copilot_service.fundamentals_service.search_companies = search
    return calls


def test_operator_plans_the_goods_tool_for_a_bilateral_question_without_sec_search(app):
    client, runtime, _ = app
    request = _operator_request("Why did US–China goods trade fall 24% this year?")
    plan, body = _message(runtime, request)

    assert plan.intent == "macro_cross_country_research"
    assert [step.tool_id for step in plan.steps if step.domain == "macro"] == [tools.GOODS_NETWORK_TOOL]
    # "Why": las noticias fechadas quedan disponibles, separadas de los datos oficiales.
    assert "external_context" in {step.domain for step in plan.steps}
    assert "attached_context" not in body  # no hay vista visible que adjuntar

    searches = _forbid_sec_search(runtime)
    model = _MessageOnlyModel(lambda message: (tools.GOODS_NETWORK_TOOL, {
        "reporter_id": "US", "partner_limit": None, "partner_code": "CHN", "include_history": True}))
    runtime.copilot_service.provider = model
    client.post("/copilot/sessions", json={"session_id": "goods-operator"})
    result = runtime.copilot_service.execute_research_operator_plan(
        _operator_request("Why did US–China goods trade fall 24% this year?", session_id="goods-operator"))

    assert result.status == "ready", (result.message, result.warnings)
    assert searches == []
    observation = model.observations[0]
    assert observation["status"] == "completed"
    assert observation["output"]["partner_detail"]["total_change_pct"] == -33.3
    assert "macro.trade_partners.us.chn.2026-08" in {source.source_id for source in result.sources}


def test_operator_fills_the_relationship_from_the_visible_trade_view(app):
    client, runtime, _ = app

    def request(session_id=None):
        return _operator_request(
            "Why did this relationship's goods trade fall?",
            context=CopilotRequestContext(current_tab="macro", workspace_mode="research", macro=MacroCopilotContext(
                mode="trade_partners", trade_partners={"reporter_id": "US", "partner_count": 8, "pinned_partner_code": "CHN"})),
            session_id=session_id,
        )

    plan, body = _message(runtime, request())
    assert tools.GOODS_NETWORK_TOOL in [step.tool_id for step in plan.steps]
    view = body["attached_context"]["goods_partner_view"]
    assert view["reporter_id"] == "US" and view["pinned_partner_code"] == "CHN"
    assert "this relationship" in view["usage"]

    def decide(message):
        attached = message["attached_context"]["goods_partner_view"]
        return tools.GOODS_NETWORK_TOOL, {"reporter_id": attached["reporter_id"], "partner_limit": None,
                                          "partner_code": attached["pinned_partner_code"], "include_history": None}

    model = _MessageOnlyModel(decide)
    runtime.copilot_service.provider = model
    client.post("/copilot/sessions", json={"session_id": "goods-view"})
    result = runtime.copilot_service.execute_research_operator_plan(request("goods-view"))
    assert result.status == "ready", (result.message, result.warnings)
    assert model.observations[0]["output"]["partner_detail"]["partner_code"] == "CHN"


def test_operator_plans_country_compare_and_attaches_the_visible_basket(app):
    _, runtime, _ = app
    plain = _message(runtime, _operator_request("Compare inflation in the US, Japan and Germany."))[0]
    assert plain.intent == "macro_cross_country_research"
    assert [step.tool_id for step in plain.steps] == [tools.COUNTRY_COMPARE_TOOL]

    request = _operator_request(
        "How does this basket compare on policy rates?",
        context=CopilotRequestContext(current_tab="macro", workspace_mode="research", macro=MacroCopilotContext(
            mode="country_compare",
            country_compare={"country_ids": ["JP", "US", "zz"], "base_country_id": "US", "weo_year": 2026,
                             "indicator_id": "policy_rate"})),
    )
    plan, body = _message(runtime, request)
    assert tools.COUNTRY_COMPARE_TOOL in [step.tool_id for step in plan.steps]
    view = body["attached_context"]["country_compare_view"]
    # La base va primera y un id desconocido se descarta.
    assert view["country_ids"] == ["US", "JP"] and view["weo_year"] == 2026 and view["chart_indicator_id"] == "policy_rate"


def test_attached_blocks_need_the_matching_visible_mode():
    def plan(tool_id):
        return CopilotOperatorPlan(intent="test", steps=[CopilotOperatorPlanStep(
            step_id="step_01", order=1, title="t", domain="macro", action_type="read_context", tool_id=tool_id)])

    trade_view = {"reporter_id": "US", "partner_count": 8, "pinned_partner_code": "CHN"}
    snapshot_mode = CopilotResearchCardRequest(domain="macro", prompt="p", context=CopilotRequestContext(
        current_tab="macro", macro=MacroCopilotContext(mode="snapshot", trade_partners=trade_view)))
    assert operator_attached_context(snapshot_mode, plan(tools.GOODS_NETWORK_TOOL)) is None
    bad_reporter = CopilotResearchCardRequest(domain="macro", prompt="p", context=CopilotRequestContext(
        current_tab="macro", macro=MacroCopilotContext(mode="trade_partners", trade_partners={"reporter_id": "XX"})))
    assert operator_attached_context(bad_reporter, plan(tools.GOODS_NETWORK_TOOL)) is None
    for tool_id in tools.CROSS_COUNTRY_TOOLS:
        assert operator_attached_context(CopilotResearchCardRequest(domain="macro", prompt="p"), plan(tool_id)) is None


# ── Planificador y argumentos por defecto ───────────────────────────────────


def test_prompt_parsing_names_economies_without_reading_pronouns():
    keys = [economy.key for economy in tools.economies_in_prompt("Tell us why U.S. trade with South Korea and Vietnam fell")]
    assert keys == ["USA", "KOR", "VNM"]
    assert tools.economies_in_prompt("help us understand it") == []
    assert [economy.key for economy in tools.economies_in_prompt("EU versus the euro area")] == ["EU", "EA"]


@pytest.mark.parametrize(
    ("prompt", "mode", "expected"),
    [
        ("Why did US–China goods trade fall 24% this year?", None, [tools.GOODS_NETWORK_TOOL]),
        ("Compare inflation in the US, Japan and Germany", None, [tools.COUNTRY_COMPARE_TOOL]),
        ("Draft a trade idea on oil", None, []),
        ("How exposed is Apple's revenue to China exports?", None, []),
        ("What stands out in this network?", "trade_partners", [tools.GOODS_NETWORK_TOOL]),
        ("Frame the active macro setup.", "trade_partners", []),
        ("Who has the highest unemployment in this basket?", "country_compare", [tools.COUNTRY_COMPARE_TOOL]),
    ],
)
def test_planned_tools_follow_the_request_or_the_view_it_refers_to(prompt, mode, expected):
    assert tools.planned_cross_country_tools(prompt, mode) == expected


def test_deterministic_arguments_come_from_the_prompt_then_the_visible_view(app):
    _, runtime, _ = app
    service = runtime.copilot_service

    def bundle(prompt, view=None):
        summary = {"visible_view": view} if view else {}
        return CopilotContextBundle(domain="macro", current_tab="macro", summary_data=summary, tool_state={"prompt": prompt})

    assert service._default_plan_execution_arguments(
        tools.GOODS_NETWORK_TOOL, bundle("Why did US–China goods trade fall?")) == {
        "reporter_id": "US", "partner_limit": None, "partner_code": "CHN", "include_history": None}
    view = {"trade_partners": {"reporter_id": "DE", "pinned_partner_code": "FRA"}}
    assert service._default_plan_execution_arguments(
        tools.GOODS_NETWORK_TOOL, bundle("Explain this relationship", view))["partner_code"] == "FRA"
    assert service._default_plan_execution_arguments(tools.GOODS_NETWORK_TOOL, bundle("Explain the trade data")) is None
    assert service._default_plan_execution_arguments(
        tools.COUNTRY_COMPARE_TOOL, bundle("Compare policy rates in Japan and the euro area, WEO 2026")) == {
        "country_ids": ["JP", "EA"], "indicator_id": "policy_rate", "weo_year": 2026, "include_history": None}
    assert service._default_plan_execution_arguments(tools.COUNTRY_COMPARE_TOOL, bundle("Compare the basket")) is None


# ── API: selección visible ───────────────────────────────────────────────────


def test_api_context_carries_a_bounded_visible_selection():
    model = CopilotRequestContextModel(current_tab="macro", macro={
        "mode": "trade_partners", "region": "US",
        "trade_partners": {"reporter_id": "US", "partner_count": 12, "pinned_partner_code": "CHN"},
    })
    macro = model.to_domain().macro
    assert macro.trade_partners == {"reporter_id": "US", "partner_count": 12, "pinned_partner_code": "CHN"}
    assert macro.country_compare is None
    with pytest.raises(ValueError):
        CopilotRequestContextModel(current_tab="macro", macro={
            "mode": "trade_partners", "trade_partners": {"reporter_id": "US", "pinned_partner_code": "CHINA"}})
    with pytest.raises(ValueError):
        CopilotRequestContextModel(current_tab="macro", macro={
            "mode": "country_compare", "country_compare": {"country_ids": ["US"] * 21}})
