from pathlib import Path
from urllib.parse import quote_plus

from pydantic import field_validator
from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    PROJECT_NAME: str = "AI Powered Education Tutoring App"

    # Assessment start/due dates are entered and stored as local wall-clock
    # time, so "now" must be read in the same zone or a future date compares as
    # past. Containers run UTC, which is why this cannot default to utcnow().
    APP_TIMEZONE: str = "Asia/Kolkata"

    DB_USER: str
    DB_PASSWORD: str
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str
    
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    MAX_LOGIN_ATTEMPTS: int = 3

    ADMIN_EMAIL: str | None = None
    ADMIN_PASSWORD: str | None = None
    ADMIN_FULL_NAME: str = "System Administrator"
    ADMIN_PHONE_NUMBER: str | None = None
    ADMIN_COUNTRY_ISO_CODE: str = "IN"
    ADMIN_SECURITY_ANSWER: str | None = None

    EMAIL_USERNAME: str | None = None
    EMAIL_PASSWORD: str | None = None
    RESEND_API_KEY: str | None = None
    EMAIL_FROM: str = "AI Tutoring App <onboarding@resend.dev>"
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    SMTP_FROM_NAME: str = "AI Tutoring App"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.6-flash"

    #Groq API Settings
    GROQ_API_KEY: str | None = None

    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_SESSION_TOKEN: str | None = None
    AWS_REGION: str = "ap-southeast-2"
    AWS_S3_BUCKET_NAME: str = "ai-tutoring-app"
    AWS_S3_PRESIGNED_URL_EXPIRE_SECONDS: int = 900
    S3_PRESIGNED_URL_EXPIRY: int = 3600
    
    AWS_EGRESS_S3_BUCKET: str = ""
    AWS_EGRESS_REGION: str = ""
    AWS_EGRESS_ACCESS_KEY_ID: str = ""
    AWS_EGRESS_SECRET_ACCESS_KEY: str = ""
    AWS_EGRESS_SESSION_TOKEN: str = ""

    SECRET_NAME: str | None = None
    IMAGE_MAX_SIZE_MB: int = 10
    DOCUMENT_MAX_SIZE_MB: int = 50
    AUDIO_MAX_SIZE_MB: int = 100
    VIDEO_MAX_SIZE_MB: int = 500
    """Twilio settings
    TWILIO_ACCOUNT_SID: str
    TWILIO_AUTH_TOKEN: str
    TWILIO_PHONE_NUMBER: str
    TWILIO_VERIFY_SERVICE_SID: str"""
    # Stripe. Optional: an environment without payment credentials must still
    # boot — the payment endpoints report themselves unconfigured instead.
    # (These were declared twice, once required and once optional; the required
    # pair stopped the app starting wherever the keys were absent.)
    STRIPE_PUBLISHABLE_KEY: str | None = None
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None

    # PayPal. Optional for the same reason.
    PAYPAL_CLIENT_ID: str | None = None
    PAYPAL_CLIENT_SECRET: str | None = None
    PAYPAL_WEBHOOK_ID: str | None = None

    # PayPal environment
    PAYPAL_BASE_URL: str = "https://api-m.sandbox.paypal.com"

    LIVEKIT_URL: str | None = None
    LIVEKIT_API_KEY: str | None = None
    LIVEKIT_API_SECRET: str | None = None

    @property
    def DATABASE_URL(self):

        password = quote_plus(self.DB_PASSWORD)

        return (
            f"mysql+pymysql://{self.DB_USER}:"
            f"{password}@"
            f"{self.DB_HOST}:"
            f"{self.DB_PORT}/"
            f"{self.DB_NAME}"
        )

    @field_validator(
        "SECRET_NAME",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_REGION",
        "AWS_S3_BUCKET_NAME",
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "STRIPE_SECRET_KEY",
        mode="before",
    )
    @classmethod
    def _strip_optional_setting(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if value.lower() in {"", "none", "null"}:
                return None
        return value

    class Config:
        env_file = BASE_DIR / ".env"
        extra = "ignore"

settings = Settings()
