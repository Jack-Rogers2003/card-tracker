import csv
import io
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from cardtracker.adapters.inbound.http import schemas
from cardtracker.adapters.inbound.http.observability import (
    MetricsRegistry,
    configure_logging,
    install_request_logging,
    report_unhandled_error,
)
from cardtracker.adapters.inbound.http.rate_limit import RateLimiter, rate_limit
from cardtracker.adapters.outbound.persistence.repositories import (
    SqlCardRepository,
    SqlCollectionRepository,
    SqlPasswordResetRepository,
    SqlRefreshSessionRepository,
    SqlSetRepository,
    SqlUserRepository,
)
from cardtracker.adapters.outbound.security import Argon2Hasher, JwtTokenIssuer
from cardtracker.application.auth import AuthService, RefreshSessionService
from cardtracker.application.cards import CardService
from cardtracker.application.collection import CollectionService
from cardtracker.config import Settings
from cardtracker.domain.errors import (
    CardNotFoundError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidCursorError,
    InvalidResetTokenError,
)
from cardtracker.domain.models import (
    CardSort,
    CardStatus,
    CollectionEntryUpdate,
    CollectionFilter,
)

bearer = HTTPBearer(auto_error=False)


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def _tokens(request: Request) -> JwtTokenIssuer:
    s: Settings = request.app.state.settings
    return JwtTokenIssuer(s.jwt_secret, s.jwt_ttl_minutes)


def get_auth(request: Request, session: SessionDep) -> AuthService:
    return AuthService(SqlUserRepository(session), Argon2Hasher(), _tokens(request))


def get_refresh_sessions(request: Request, session: SessionDep) -> RefreshSessionService:
    settings: Settings = request.app.state.settings
    return RefreshSessionService(
        SqlRefreshSessionRepository(session), settings.refresh_token_ttl_days
    )


def get_password_resets(session: SessionDep) -> SqlPasswordResetRepository:
    return SqlPasswordResetRepository(session)


def get_cards(session: SessionDep) -> CardService:
    return CardService(SqlCardRepository(session), SqlSetRepository(session))


def get_collection(session: SessionDep) -> CollectionService:
    return CollectionService(SqlCardRepository(session), SqlCollectionRepository(session))


def current_user_id(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    user_id = _tokens(request).verify(creds.credentials) if creds else None
    if user_id is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user_id


def optional_user_id(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str | None:
    return _tokens(request).verify(creds.credentials) if creds else None


router = APIRouter()


@router.get("/health")
def health(session: SessionDep) -> dict[str, str]:
    return _check_database(session)


@router.get("/health/ready")
def readiness(session: SessionDep) -> dict[str, str]:
    return _check_database(session)


@router.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    if not settings.metrics_enabled:
        raise HTTPException(status_code=404, detail="Metrics disabled")
    registry: MetricsRegistry = request.app.state.metrics
    return Response(
        content=registry.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


def _check_database(session: Session) -> dict[str, str]:
    try:
        session.execute(select(1))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok"}


def _set_refresh_cookie(response: Response, request: Request, token: str) -> None:
    settings: Settings = request.app.state.settings
    response.set_cookie(
        "refresh_token",
        token,
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
        path="/auth",
    )


_auth_rate_limit = Depends(rate_limit("auth", "auth_rate_limit_per_minute"))
_search_rate_limit = Depends(rate_limit("search", "search_rate_limit_per_minute"))


@router.post("/auth/register", status_code=201, dependencies=[_auth_rate_limit])
def register(
    body: schemas.Credentials,
    request: Request,
    response: Response,
    auth: Annotated[AuthService, Depends(get_auth)],
    sessions: Annotated[RefreshSessionService, Depends(get_refresh_sessions)],
):
    user, access_token = auth.register(body.email, body.password)
    _set_refresh_cookie(response, request, sessions.create(user.id))
    return schemas.TokenOut(access_token=access_token, email=user.email)


@router.post("/auth/login", dependencies=[_auth_rate_limit])
def login(
    body: schemas.Credentials,
    request: Request,
    response: Response,
    auth: Annotated[AuthService, Depends(get_auth)],
    sessions: Annotated[RefreshSessionService, Depends(get_refresh_sessions)],
):
    user, access_token = auth.login(body.email, body.password)
    _set_refresh_cookie(response, request, sessions.create(user.id))
    return schemas.TokenOut(access_token=access_token, email=user.email)


def _check_browser_origin(request: Request) -> None:
    settings: Settings = request.app.state.settings
    if request.headers.get("origin") not in settings.cors_origins:
        raise HTTPException(status_code=403, detail="Origin not allowed")


@router.post("/auth/refresh", response_model=schemas.TokenOut, dependencies=[_auth_rate_limit])
def refresh(
    request: Request,
    response: Response,
    sessions: Annotated[RefreshSessionService, Depends(get_refresh_sessions)],
    session: SessionDep,
):
    _check_browser_origin(request)
    token = request.cookies.get("refresh_token")
    result = sessions.rotate(token) if token else None
    if result is None:
        raise HTTPException(status_code=401, detail="Refresh session expired")
    user_id, replacement = result
    user = SqlUserRepository(session).get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Refresh session expired")
    _set_refresh_cookie(response, request, replacement)
    return schemas.TokenOut(access_token=_tokens(request).issue(user_id), email=user.email)


@router.post("/auth/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    sessions: Annotated[RefreshSessionService, Depends(get_refresh_sessions)],
) -> None:
    _check_browser_origin(request)
    token = request.cookies.get("refresh_token")
    if token:
        sessions.revoke(token)
    settings: Settings = request.app.state.settings
    response.delete_cookie(
        "refresh_token",
        path="/auth",
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )


@router.post("/auth/password", status_code=204, dependencies=[_auth_rate_limit])
def change_password(
    body: schemas.PasswordChangeIn,
    user_id: Annotated[str, Depends(current_user_id)],
    auth: Annotated[AuthService, Depends(get_auth)],
    sessions: Annotated[RefreshSessionService, Depends(get_refresh_sessions)],
) -> None:
    auth.change_password(user_id, body.current_password, body.new_password)
    sessions.revoke_for_user(user_id)


@router.post(
    "/auth/password/reset-request",
    status_code=202,
    response_model=schemas.PasswordResetRequestOut,
    dependencies=[_auth_rate_limit],
)
def request_password_reset(
    body: schemas.PasswordResetRequestIn,
    request: Request,
    auth: Annotated[AuthService, Depends(get_auth)],
    resets: Annotated[SqlPasswordResetRepository, Depends(get_password_resets)],
) -> schemas.PasswordResetRequestOut:
    token = auth.request_password_reset(body.email, resets)
    settings: Settings = request.app.state.settings
    if token is not None:
        logging.getLogger("cardtracker.auth").info("password_reset_requested")
    return schemas.PasswordResetRequestOut(
        detail="If an account exists for that email, a password reset token has been issued.",
        reset_token=token if settings.env != "production" else None,
    )


@router.post("/auth/password/reset", status_code=204, dependencies=[_auth_rate_limit])
def confirm_password_reset(
    body: schemas.PasswordResetConfirmIn,
    auth: Annotated[AuthService, Depends(get_auth)],
    resets: Annotated[SqlPasswordResetRepository, Depends(get_password_resets)],
    sessions: Annotated[RefreshSessionService, Depends(get_refresh_sessions)],
) -> None:
    user_id = auth.reset_password(body.token, body.new_password, resets)
    sessions.revoke_for_user(user_id)


@router.delete("/auth/me", status_code=204, dependencies=[_auth_rate_limit])
def delete_account(
    body: schemas.AccountDeleteIn,
    request: Request,
    response: Response,
    user_id: Annotated[str, Depends(current_user_id)],
    auth: Annotated[AuthService, Depends(get_auth)],
) -> None:
    auth.delete_account(user_id, body.password)
    settings: Settings = request.app.state.settings
    response.delete_cookie(
        "refresh_token",
        path="/auth",
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )


@router.get("/sets", response_model=list[schemas.CardSetOut])
def list_sets(
    service: Annotated[CardService, Depends(get_cards)],
    *,
    language: str | None = None,
):
    return [asdict(s) for s in service.list_sets(language)]


@router.get("/cards", response_model=schemas.CardPageOut, dependencies=[_search_rate_limit])
def list_cards(
    service: Annotated[CardService, Depends(get_cards)],
    user_id: Annotated[str | None, Depends(optional_user_id)],
    *,
    language: str | None = None,
    set_id: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: CollectionFilter | None = None,
    sort: CardSort = CardSort.NUMBER,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    cursor: str | None = None,
):
    page = service.list(
        language,
        set_id,
        q,
        limit,
        offset=offset,
        cursor=cursor,
        user_id=user_id,
        status_filter=status,
        sort=sort,
    )
    return {
        "items": [asdict(c) for c in page.items],
        "next_cursor": page.next_cursor,
    }


@router.get("/collection", response_model=list[schemas.CollectionEntryOut])
def list_collection(
    user_id: Annotated[str, Depends(current_user_id)],
    service: Annotated[CollectionService, Depends(get_collection)],
):
    return [asdict(entry) for entry in service.list_entries_for_user(user_id)]


@router.get("/collection/cards", response_model=list[schemas.CollectionCardOut])
def list_collection_cards(
    user_id: Annotated[str, Depends(current_user_id)],
    service: Annotated[CollectionService, Depends(get_collection)],
    status: CardStatus | None = None,
):
    return [
        {
            **asdict(item.card),
            "status": item.status,
            "quantity": item.quantity,
            "variant": item.variant,
            "condition": item.condition,
            "notes": item.notes,
        }
        for item in service.list_items(user_id, status)
    ]


@router.get("/collection/progress", response_model=list[schemas.SetProgressOut])
def collection_progress(
    user_id: Annotated[str, Depends(current_user_id)],
    service: Annotated[CollectionService, Depends(get_collection)],
):
    return [asdict(progress) for progress in service.list_progress(user_id)]


@router.get("/collection/export")
def export_collection(
    user_id: Annotated[str, Depends(current_user_id)],
    service: Annotated[CollectionService, Depends(get_collection)],
    format: Literal["json", "csv"] = "json",
) -> Response:
    entries = list(service.list_entries_for_user(user_id))
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["card_id", "status", "quantity", "variant", "condition", "notes"])
        for entry in entries:
            writer.writerow(
                [
                    entry.card_id,
                    entry.status.value,
                    entry.quantity,
                    entry.variant.value,
                    entry.condition.value,
                    entry.notes or "",
                ]
            )
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="collection.csv"'},
        )
    payload = [schemas.CollectionEntryOut(**asdict(entry)).model_dump() for entry in entries]
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="collection.json"'},
    )


@router.post("/collection/import", response_model=schemas.CollectionImportOut)
def import_collection(
    body: schemas.CollectionImportIn,
    user_id: Annotated[str, Depends(current_user_id)],
    service: Annotated[CollectionService, Depends(get_collection)],
) -> schemas.CollectionImportOut:
    imported, skipped = service.import_entries(
        user_id,
        [
            CollectionEntryUpdate(
                card_id=e.card_id,
                status=e.status,
                quantity=e.quantity,
                variant=e.variant,
                condition=e.condition,
                notes=e.notes,
            )
            for e in body.entries
        ],
        replace=body.replace,
    )
    return schemas.CollectionImportOut(imported=imported, skipped=skipped)


@router.put("/collection/{card_id}", status_code=204)
def set_status(
    card_id: str,
    body: schemas.StatusIn,
    user_id: Annotated[str, Depends(current_user_id)],
    service: Annotated[CollectionService, Depends(get_collection)],
) -> None:
    service.set_status(
        user_id,
        card_id,
        body.status,
        quantity=body.quantity,
        variant=body.variant,
        condition=body.condition,
        notes=body.notes,
    )


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    configure_logging()
    settings = settings or Settings()
    engine = engine or create_engine(settings.database_url, pool_pre_ping=True)
    app = FastAPI(title="Card Tracker API")
    metrics = MetricsRegistry()
    app.state.settings = settings
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    app.state.rate_limiter = RateLimiter()
    app.state.metrics = metrics

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
        )
        return response

    install_request_logging(app, metrics)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=True,
    )

    @app.exception_handler(EmailAlreadyRegisteredError)
    def _taken(_: Request, __: EmailAlreadyRegisteredError) -> JSONResponse:
        return JSONResponse({"detail": "Email already registered"}, status_code=409)

    @app.exception_handler(InvalidCredentialsError)
    def _invalid(_: Request, __: InvalidCredentialsError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid credentials"}, status_code=401)

    @app.exception_handler(CardNotFoundError)
    def _missing(_: Request, __: CardNotFoundError) -> JSONResponse:
        return JSONResponse({"detail": "Card not found"}, status_code=404)

    @app.exception_handler(InvalidCursorError)
    def _bad_cursor(_: Request, __: InvalidCursorError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid pagination cursor"}, status_code=400)

    @app.exception_handler(InvalidResetTokenError)
    def _bad_reset_token(_: Request, __: InvalidResetTokenError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid or expired reset token"}, status_code=400)

    @app.exception_handler(Exception)
    def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        report_unhandled_error(
            settings.error_report_webhook_url,
            request_id=getattr(request.state, "request_id", None),
            method=request.method,
            path=request.url.path,
            exc=exc,
        )
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    app.include_router(router)

    if not settings.r2_bucket:  # local dev: serve images from disk
        image_dir = Path(settings.local_image_dir)
        image_dir.mkdir(parents=True, exist_ok=True)
        app.mount("/images", StaticFiles(directory=image_dir), name="images")
    return app
