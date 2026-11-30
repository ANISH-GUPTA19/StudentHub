import os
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


def require_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_config() -> AppConfig:
    environment = os.getenv("ENVIRONMENT", "Production")
    if environment == "Development":
        database_url = os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://studenthub:studenthub@localhost:5432/studenthub",
        )
        storage_connection_string = os.getenv("STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true")
    else:
        database_url = require_setting("DATABASE_URL")
        storage_connection_string = os.getenv("STORAGE_CONNECTION_STRING")

    auth_secret = os.getenv("AUTH_SECRET")
    if environment != "Development" and not auth_secret:
        raise RuntimeError("Missing required environment variable: AUTH_SECRET")

    raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    cors_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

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
