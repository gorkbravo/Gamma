from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.json_response import GammaJSONResponse
from src.api.session_auth import (
    GAMMA_SESSION_HEADER,
    LOCAL_BROWSER_ORIGINS,
    GammaSessionMiddleware,
    GammaWebSocketSessionMiddleware,
    resolve_session_token,
)
from src.api.routes import (
    copilot_router,
    commodities_router,
    crypto_router,
    fundamentals_router,
    ideas_router,
    iv_router,
    macro_router,
    maritime_router,
    news_router,
    portfolio_router,
    prediction_markets_router,
    research_router,
    risk_router,
    sitrep_router,
    system_router,
)
from src.application.runtime import ApplicationRuntime, get_runtime
from src.services.copilot_store import CopilotSessionModeError
from src.services.fundamentals_adapters import SecIdentityMissingError


def create_app(runtime: ApplicationRuntime | None = None, *, session_token: str | None = None) -> FastAPI:
    owns_runtime = runtime is None
    runtime_instance = runtime or get_runtime()
    resolved_session_token = resolve_session_token(session_token)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.runtime = runtime_instance
        # GUA-20260903-10: cada petición urllib saliente queda atribuida y contada en el ledger,
        # también los HTTPError que los adaptadores convierten en avisos.
        from src.services.provider_usage import install_http_usage_recorder

        usage_ledger = getattr(runtime_instance, "provider_usage", None)
        if usage_ledger is not None:
            install_http_usage_recorder(usage_ledger)
        if owns_runtime:
            # GUA-20261021-14a: conexión opcional con TWS (IB_AUTO_CONNECT=true), en segundo
            # plano y sin reintentos; un runtime inyectado (tests, scripts) nunca conecta solo.
            from src.application.runtime import start_ib_auto_connect

            start_ib_auto_connect(runtime_instance)
            # Workstream 12 - Ideas (I2): evaluar criterios al arrancar, tras cada cierre y,
            # con TWS conectado, intradía; solo mientras Gamma está abierto.
            from src.application.runtime import start_idea_evaluation

            start_idea_evaluation(runtime_instance)
        yield
        if owns_runtime:
            runtime_instance.shutdown()

    app = FastAPI(
        title="Gamma API",
        version="0.1.0",
        lifespan=lifespan,
        default_response_class=GammaJSONResponse,
    )
    app.state.runtime = runtime_instance
    app.state.gamma_session_token = resolved_session_token
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(LOCAL_BROWSER_ORIGINS),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", GAMMA_SESSION_HEADER],
    )
    app.add_middleware(GammaSessionMiddleware, session_token=resolved_session_token)
    # El middleware HTTP no ve los WebSocket: sin esta guardia, /maritime/live/ws aceptaba
    # cualquier conexión (también desde otra página del navegador) y usaba la clave AISstream.
    app.add_middleware(
        GammaWebSocketSessionMiddleware,
        session_token=resolved_session_token,
        allowed_origins=LOCAL_BROWSER_ORIGINS,
    )
    # Sin identidad SEC no se llama a sec.gov: se responde 428 con un código estable para
    # que la interfaz ofrezca abrir el asistente en el paso de identidad.
    app.add_exception_handler(SecIdentityMissingError, _sec_identity_missing_response)
    # Seguir en modo real un hilo creado con datos de demo: 409 con código estable.
    app.add_exception_handler(CopilotSessionModeError, _copilot_session_mode_response)
    app.include_router(system_router)
    app.include_router(copilot_router)
    app.include_router(commodities_router)
    app.include_router(crypto_router)
    app.include_router(fundamentals_router)
    app.include_router(portfolio_router)
    app.include_router(research_router)
    app.include_router(sitrep_router)
    app.include_router(ideas_router)
    app.include_router(macro_router)
    app.include_router(maritime_router)
    app.include_router(news_router)
    app.include_router(prediction_markets_router)
    app.include_router(risk_router)
    app.include_router(iv_router)
    return app



async def _sec_identity_missing_response(_request, exc: Exception) -> GammaJSONResponse:
    return GammaJSONResponse(
        status_code=428,
        content={"detail": str(exc), "code": getattr(exc, "code", "sec_identity_missing")},
    )


async def _copilot_session_mode_response(_request, exc: Exception) -> GammaJSONResponse:
    return GammaJSONResponse(
        status_code=409,
        content={"detail": str(exc), "code": getattr(exc, "code", "copilot_session_demo_only")},
    )


app = create_app()
