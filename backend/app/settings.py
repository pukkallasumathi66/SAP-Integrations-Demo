from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://sap:sap@localhost:5432/sap_poc"
    cors_origins: str = "http://localhost:5173"
    oidc_issuer_url: str = "http://localhost:8080/realms/sap-poc"
    oidc_jwks_url: str = "http://localhost:8080/realms/sap-poc/protocol/openid-connect/certs"
    oidc_audience: str = "sap-poc-api"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
