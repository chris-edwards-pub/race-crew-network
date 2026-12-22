import os

# Values that must never sign sessions outside tests/debug (create_app refuses them)
PLACEHOLDER_SECRET_KEYS = {"", "dev-secret-change-me", "change-me-to-a-random-string"}


def _env_flag(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    # Required: create_app() refuses to start without a real value (except tests/debug)
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    # Session cookie: HTTPS-only by default (production is HTTPS); local http sets it false
    SESSION_COOKIE_SECURE = _env_flag("SESSION_COOKIE_SECURE", True)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    # Required for the SES bounce/complaint webhook: the only SNS topic it accepts
    SES_SNS_TOPIC_ARN = os.environ.get("SES_SNS_TOPIC_ARN", "")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "mysql+pymysql://racecrew:racecrew@localhost:3306/racecrew",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Send RSVP emails in a background thread after the response (tests run them inline)
    BACKGROUND_TASKS = _env_flag("BACKGROUND_TASKS", True)
    PREFERRED_URL_SCHEME = os.environ.get("PREFERRED_URL_SCHEME", "https")
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10MB max upload
    PROFILE_IMAGE_MAX_BYTES = 10 * 1024 * 1024
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", "uploads")
    BUCKET_NAME = os.environ.get("BUCKET_NAME", "")
    AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
    SES_ACCESS_KEY_ID = os.environ.get("SES_ACCESS_KEY_ID", "")
    SES_SECRET_ACCESS_KEY = os.environ.get("SES_SECRET_ACCESS_KEY", "")
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
