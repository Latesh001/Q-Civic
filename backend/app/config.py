from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Q-Civic: Quantum-Enabled Smart Civic Resolution System"
    API_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Database: Native MongoDB backend (defaults to local MongoDB server on 27017)
    MONGODB_URI: str = "mongodb://127.0.0.1:27017"
    MONGODB_DB_NAME: str = "qcivic_db"
    DATABASE_URL: str = "mongodb://127.0.0.1:27017/qcivic_db"

    # JWT & Security
    SECRET_KEY: str = "qcivic-dev-secret-change-in-production-min-32-chars-2026"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RATE_LIMIT_REQUESTS: int = 120
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # Storage (local or optional S3)
    UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    STORAGE_BACKEND: str = "local"  # "local" or "s3"
    S3_BUCKET: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""

    # GIS / OSRM
    OSRM_BASE_URL: str = "https://router.project-osrm.org"
    ENABLE_EXTERNAL_OSRM: bool = False  # Safe offline deterministic road-network factor when False

    # IoT / MQTT
    MQTT_BROKER_HOST: str = "localhost"
    MQTT_BROKER_PORT: int = 1883
    MQTT_TOPIC_PREFIX: str = "qcivic/waste/bins"
    ENABLE_MQTT_CLIENT: bool = False

    # Quantum Engine
    QUANTUM_SHOTS: int = 512
    QUANTUM_MAX_QUBITS: int = 14
    QUANTUM_TIMEOUT_SECONDS: float = 15.0
    DWAVE_API_TOKEN: str = ""
    IBM_QUANTUM_TOKEN: str = ""

    # Notifications / SMTP Return Email (supports SMTP_* and MAIL_* env vars)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@qcivic.gov"
    SMTP_USE_TLS: bool = True

    MAIL_SERVER: str = ""
    MAIL_PORT: int = 587
    MAIL_USE_TLS: bool = True
    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: str = ""
    MAIL_DEFAULT_SENDER: str = ""

    @property
    def effective_smtp_host(self) -> str:
        return self.SMTP_HOST or self.MAIL_SERVER

    @property
    def effective_smtp_port(self) -> int:
        return self.SMTP_PORT if self.SMTP_HOST else self.MAIL_PORT

    @property
    def effective_smtp_user(self) -> str:
        return self.SMTP_USER or self.MAIL_USERNAME

    @property
    def effective_smtp_password(self) -> str:
        return self.SMTP_PASSWORD or self.MAIL_PASSWORD

    @property
    def effective_smtp_sender(self) -> str:
        return self.MAIL_DEFAULT_SENDER or self.SMTP_FROM_EMAIL or self.effective_smtp_user

    @property
    def effective_smtp_tls(self) -> bool:
        return self.SMTP_USE_TLS if self.SMTP_HOST else self.MAIL_USE_TLS

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"


settings = Settings()
