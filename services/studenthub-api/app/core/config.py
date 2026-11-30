import os
import tempfile
from dataclasses import dataclass


@dataclass(frozen=True)
class AppConfig:
    environment: str
    database_url: str
    storage_connection_string: str | None
    azure_openai_endpoint: str | None
    azure_openai_api_key: str | None
    azure_openai_deployment: str | None
    openai_api_key: str | None
    openai_model: str
    auth_secret: str
    cors_origins: list[str]
    upi_merchant_vpa: str | None
    upi_merchant_name: str
    razorpay_key_id: str | None
    razorpay_key_secret: str | None
    razorpay_webhook_secret: str | None


def normalize_database_url(raw_url: str) -> str:
    """Ensure PostgreSQL URLs use the installed psycopg v3 SQLAlchemy driver."""
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgres://")
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgresql://")
    return raw_url


def get_upload_dir() -> str:
    """Return a writable upload directory (uses /tmp on Vercel read-only serverless FS)."""
    if os.getenv("VERCEL"):
        return os.path.join(tempfile.gettempdir(), "studenthub-uploads")
    return os.path.join(os.getcwd(), "uploads")


def get_ephemeral_sqlite_url() -> str:
    """Return a writable SQLite URL in the temp directory for zero-DB demo deployments."""
    db_path = os.path.join(tempfile.gettempdir(), "studenthub.db").replace("\\", "/")
    return f"sqlite:///{db_path}"


def require_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_config() -> AppConfig:
    environment = os.getenv("ENVIRONMENT", "Production")
    raw_db = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
    allow_ephemeral = bool(os.getenv("VERCEL")) or os.getenv("ALLOW_EPHEMERAL_DB", "").lower() in {"1", "true", "yes"}
    if environment == "Development":
        if raw_db:
            database_url = raw_db
        elif os.getenv("ALLOW_EPHEMERAL_DB", "").lower() in {"1", "true", "yes"}:
            database_url = get_ephemeral_sqlite_url()
        else:
            database_url = "postgresql+psycopg://studenthub:studenthub@localhost:5432/studenthub"
        storage_connection_string = os.getenv("STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true")
    else:
        if raw_db:
            database_url = raw_db
        elif allow_ephemeral:
            database_url = get_ephemeral_sqlite_url()
        else:
            raise RuntimeError("Missing required environment variable: DATABASE_URL")
        storage_connection_string = os.getenv("STORAGE_CONNECTION_STRING")

    database_url = normalize_database_url(database_url)

    auth_secret = os.getenv("AUTH_SECRET")
    if environment != "Development" and not auth_secret:
        raise RuntimeError("Missing required environment variable: AUTH_SECRET")

    raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    cors_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    for vercel_host in (os.getenv("VERCEL_URL"), os.getenv("VERCEL_PROJECT_PRODUCTION_URL")):
        if vercel_host:
            origin = f"https://{vercel_host.strip()}"
            if origin not in cors_origins:
                cors_origins.append(origin)

    return AppConfig(
        environment=environment,
        database_url=database_url,
        storage_connection_string=storage_connection_string,
        azure_openai_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT") or None,
        azure_openai_api_key=os.getenv("AZURE_OPENAI_API_KEY") or None,
        azure_openai_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT") or None,
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        auth_secret=auth_secret or "studenthub-development-secret",
        cors_origins=cors_origins,
        upi_merchant_vpa=os.getenv("UPI_MERCHANT_VPA") or None,
        upi_merchant_name=os.getenv("UPI_MERCHANT_NAME", "StudentHub"),
        razorpay_key_id=os.getenv("RAZORPAY_KEY_ID") or None,
        razorpay_key_secret=os.getenv("RAZORPAY_KEY_SECRET") or None,
        razorpay_webhook_secret=os.getenv("RAZORPAY_WEBHOOK_SECRET") or None,
    )
