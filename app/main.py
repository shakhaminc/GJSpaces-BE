from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import api_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.services.domain_sync_service import backfill_existing_submissions
from app.services.dynamic_table_service import ensure_dynamic_table_for_form_type
from app.services.form_service import list_form_types, seed_default_client_forms, seed_default_form_types
from app.services.lead_config_service import seed_default_lead_configs
from app.services.user_service import seed_default_roles_and_super_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initializes database tables and seeds master roles, Super Admin, and lead configs."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                "ALTER TABLE forms ADD COLUMN IF NOT EXISTS "
                "form_type_id INTEGER REFERENCES form_types(id) ON DELETE RESTRICT"
            )
        )
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_forms_form_type_id ON forms (form_type_id)")
        )
        # Allow email/contact reuse after soft-delete via PostgreSQL partial unique indexes
        await conn.execute(text("DROP INDEX IF EXISTS ix_users_email"))
        await conn.execute(text("DROP INDEX IF EXISTS ix_users_contact_number"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_contact_number ON users (contact_number)"))
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_active "
                "ON users (LOWER(email)) WHERE is_deleted = false"
            )
        )
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_contact_active "
                "ON users (contact_number) WHERE is_deleted = false"
            )
        )

    async with AsyncSessionLocal() as session:
        await seed_default_roles_and_super_admin(session)
        await seed_default_lead_configs(session)
        await seed_default_form_types(session)
        await seed_default_client_forms(session)
        for ft in await list_form_types(session):
            await ensure_dynamic_table_for_form_type(session, ft.form_type)
        await session.commit()
        await backfill_existing_submissions(session)

    yield

    await engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend API for GJ Spaces Centralized CRM - Authentication, RBAC, and Workforce Management",
    version="1.0.0",
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

_PROTECTED_PREFIXES = (
    "/me",
    "/users",
    "/attendance",
    "/lead-sources",
    "/lead-categories",
    "/lead-statuses",
    "/forms",
    "/crm",
    "/raw-leads",
    "/leads",
    "/projects",
    "/plottings",
    "/commercial-projects",
    "/loans",
)


@app.middleware("http")
async def require_bearer_header_on_protected_routes(request: Request, call_next):
    """
    Ensures missing Bearer credentials on protected paths (including /forms/types* and invalid
    HTTP methods / trailing slashes on protected paths) return 401 before Starlette 405 matching.
    """
    path = request.url.path
    if request.method != "OPTIONS":
        needs_auth = any(path == p or path.startswith(f"{p}/") for p in _PROTECTED_PREFIXES)
        if not needs_auth and path.startswith("/enquiries"):
            # POST /enquiries/consultation and POST /enquiries/loan are public; other methods/routes require auth
            needs_auth = request.method != "POST"
        if needs_auth:
            auth_header = request.headers.get("authorization") or ""
            scheme, _, token = auth_header.partition(" ")
            if scheme.lower() != "bearer" or not token.strip():
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={
                        "detail": "Authentication credentials are missing. Please provide a valid access token."
                    },
                    headers={"WWW-Authenticate": "Bearer"},
                )
    return await call_next(request)


# CORS Middleware setup (registered after auth middleware so CORS stays outermost)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Router directly (no api/v1 prefix)
app.include_router(api_router)


def _sanitize_validation_errors(obj):
    if isinstance(obj, bytes):
        try:
            decoded = obj.decode("utf-8")
            return decoded if len(decoded) <= 200 else f"{decoded[:200]}..."
        except UnicodeDecodeError:
            return f"<binary data ({len(obj)} bytes)>"
    if isinstance(obj, list):
        return [_sanitize_validation_errors(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_validation_errors(v) for k, v in obj.items()}
    return obj


@app.exception_handler(RequestValidationError)
async def safe_validation_exception_handler(request: Request, exc: RequestValidationError):
    """Prevents 500 UnicodeDecodeError when binary multipart payloads hit JSON endpoints."""
    sanitized = _sanitize_validation_errors(exc.errors())
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": jsonable_encoder(sanitized)},
    )


@app.get("/", tags=["Health"])
async def root():
    """Service status and interactive documentation entry point."""
    return {
        "service": settings.PROJECT_NAME,
        "status": "online",
        "documentation": "/docs",
        "version": "1.0.0",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for container and uptime monitors."""
    return {"status": "healthy"}
