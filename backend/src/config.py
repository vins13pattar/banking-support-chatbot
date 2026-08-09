"""Application configuration loaded from environment variables."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Central application settings.

    Values are loaded from environment variables or a .env file.
    """

    # --- Database ---
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/banking_chatbot"

    # --- LLM ---
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.1

    # --- LangSmith ---
    langsmith_api_key: str = ""
    langsmith_project: str = "banking-support-chatbot"
    langsmith_tracing: bool = False

    # --- Agent Server ---
    langgraph_api_url: str = "http://localhost:2024"
    # Must match the graph key registered in backend/langgraph.json.
    langgraph_assistant_id: str = "banking_support"

    # --- Authenticated BFF ---
    app_environment: str = "development"
    oidc_jwks_url: str = ""
    oidc_issuer: str = ""
    oidc_audience: str = ""
    oidc_allowed_algorithms: list[str] = ["RS256"]
    oidc_roles_claim: str = "roles"
    oidc_tenant_claim: str = "tenant_id"
    oidc_customer_id_claim: str = "customer_id"
    oidc_assurance_claim: str = "acr"
    oidc_session_id_claim: str = "sid"
    oidc_authentication_time_claim: str = "auth_time"
    oidc_clock_skew_seconds: int = 30
    workforce_step_up_values: list[str] = ["aal2", "phr"]
    workforce_step_up_max_age_seconds: int = 900
    bff_service_token: SecretStr = SecretStr("")
    bff_context_signing_secret: SecretStr = SecretStr("")
    flagship_approval_signing_secret: SecretStr = SecretStr("")
    flagship_operation_ledger_path: str = ".runtime/flagship-operation-ledger.sqlite3"
    bff_context_ttl_seconds: int = 60
    bff_max_request_body_bytes: int = 1_048_576
    bff_upstream_timeout_seconds: float = 60.0

    # --- Custom API ---
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: list[str] = [
        "http://localhost:3000",  # Agent Chat UI
        "http://localhost:5173",  # Admin Dashboard (Vite dev)
    ]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    def production_security_errors(self) -> list[str]:
        """Return fail-closed startup errors for a production BFF deployment."""

        if self.app_environment.lower() != "production":
            return []
        errors: list[str] = []
        required_text = {
            "OIDC_JWKS_URL": self.oidc_jwks_url,
            "OIDC_ISSUER": self.oidc_issuer,
            "OIDC_AUDIENCE": self.oidc_audience,
        }
        errors.extend(name for name, value in required_text.items() if not value.strip())
        secrets = {
            "BFF_SERVICE_TOKEN": self.bff_service_token.get_secret_value(),
            "BFF_CONTEXT_SIGNING_SECRET": self.bff_context_signing_secret.get_secret_value(),
            "FLAGSHIP_APPROVAL_SIGNING_SECRET": (
                self.flagship_approval_signing_secret.get_secret_value()
            ),
        }
        placeholder_markers = ("replace", "example", "change-me", "placeholder")
        errors.extend(
            name
            for name, value in secrets.items()
            if len(value) < 32 or any(marker in value.lower() for marker in placeholder_markers)
        )
        if secrets["BFF_SERVICE_TOKEN"] == secrets["BFF_CONTEXT_SIGNING_SECRET"]:
            errors.append("BFF_INTERNAL_SECRETS_MUST_DIFFER")
        if len(set(secrets.values())) != len(secrets):
            errors.append("SECURITY_SIGNING_SECRETS_MUST_DIFFER")
        if self.oidc_jwks_url and not self.oidc_jwks_url.startswith("https://"):
            errors.append("OIDC_JWKS_URL")
        if self.oidc_issuer and not self.oidc_issuer.startswith("https://"):
            errors.append("OIDC_ISSUER")
        if not self.oidc_allowed_algorithms or any(
            algorithm.startswith("HS") or algorithm == "none"
            for algorithm in self.oidc_allowed_algorithms
        ):
            errors.append("OIDC_ALLOWED_ALGORITHMS")
        required_claim_names = {
            "OIDC_ROLES_CLAIM": self.oidc_roles_claim,
            "OIDC_TENANT_CLAIM": self.oidc_tenant_claim,
            "OIDC_CUSTOMER_ID_CLAIM": self.oidc_customer_id_claim,
            "OIDC_ASSURANCE_CLAIM": self.oidc_assurance_claim,
            "OIDC_SESSION_ID_CLAIM": self.oidc_session_id_claim,
            "OIDC_AUTHENTICATION_TIME_CLAIM": self.oidc_authentication_time_claim,
        }
        errors.extend(name for name, value in required_claim_names.items() if not value.strip())
        if not 60 <= self.workforce_step_up_max_age_seconds <= 3_600:
            errors.append("WORKFORCE_STEP_UP_MAX_AGE_SECONDS")
        if not 10 <= self.bff_context_ttl_seconds <= 120:
            errors.append("BFF_CONTEXT_TTL_SECONDS")
        if any(
            origin.startswith("http://") or "localhost" in origin for origin in self.cors_origins
        ):
            errors.append("CORS_ORIGINS")
        lowered_database_url = self.database_url.lower()
        if "postgres:postgres@" in lowered_database_url or "@localhost" in lowered_database_url:
            errors.append("DATABASE_URL")
        return sorted(set(errors))


settings = Settings()
