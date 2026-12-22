from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://sap:sap@localhost:5432/sap_poc"
    cors_origins: str = "http://localhost:5173"
    oidc_issuer_url: str = "http://localhost:8080/realms/sap-poc"
    oidc_jwks_url: str = "http://localhost:8080/realms/sap-poc/protocol/openid-connect/certs"
    oidc_audience: str = "sap-poc-api"
    assistant_provider: Literal["vertex_ai", "ollama"] = "vertex_ai"
    vertex_ai_project: str | None = None
    vertex_ai_location: str = "us-central1"
    vertex_ai_model: str = "gemini-2.5-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
