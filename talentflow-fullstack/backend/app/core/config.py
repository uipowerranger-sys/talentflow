from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "TalentFlow API"
    environment: str = "development"
    api_prefix: str = "/api"
    database_url: str = "postgresql+psycopg://talentflow:talentflow@localhost:5432/talentflow"
    jwt_secret_key: str = "replace-this-before-deploying"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    resume_storage_dir: str = "./var/resumes"
    azure_storage_connection_string: str = ""
    azure_resume_container: str = "resumes"
    max_resume_size_bytes: int = 10 * 1024 * 1024
    redis_url: str = "redis://localhost:6379/0"
    match_weight_required_skills: float = 0.40
    match_weight_experience: float = 0.25
    match_weight_technical_stack: float = 0.20
    match_weight_domain_role: float = 0.10
    match_weight_education: float = 0.05
    # Single sign-on with any OpenID Connect provider (Microsoft Entra ID, Google Workspace, Okta, ...).
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_provider_name: str = "your company account"
    oidc_scopes: str = "openid email profile"
    oidc_redirect_uri: str = ""
    frontend_url: str = "http://localhost:5173"
    sso_allowed_domains: str = ""
    sso_auto_provision: bool = True
    employee_self_registration: bool = True
    # Shared secret for HR-system (HRIS) employee sync; leave empty to disable the endpoint.
    hris_sync_token: str = ""
    # Ready-made HR-system connector: bamboohr, workday, or successfactors (leave empty for none).
    hris_provider: str = ""
    hris_deactivate_missing: bool = False
    bamboohr_subdomain: str = ""
    bamboohr_api_key: str = ""
    workday_report_url: str = ""
    workday_username: str = ""
    workday_password: str = ""
    successfactors_base_url: str = ""
    successfactors_username: str = ""
    successfactors_password: str = ""
    # Email notifications (optional). Leave SMTP_HOST empty to keep notifications in-app only.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    # Optional Slack or Microsoft Teams incoming-webhook URL for HR alerts (new applications, messages).
    hr_alert_webhook_url: str = ""
    # Optional learning-platform search link used when HR has not added a course for a skill,
    # e.g. https://www.linkedin.com/learning/search?keywords={skill}
    learning_search_url: str = ""
    # Optional AI skill inference from resume work history (sends resume text to the Anthropic API).
    # Credentials come from ANTHROPIC_API_KEY.
    ai_skill_inference: bool = False
    ai_model: str = "claude-opus-5-5"
    ai_effort: str = "low"

    @property
    def sso_enabled(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id and self.oidc_client_secret and self.oidc_redirect_uri)

    @property
    def sso_allowed_domain_list(self) -> list[str]:
        return [domain.strip().lower().lstrip("@") for domain in self.sso_allowed_domains.split(",") if domain.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
