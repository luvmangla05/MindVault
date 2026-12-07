from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./mindvault.db"
    jwt_secret: str
    frontend_origin: str = "http://localhost:3000"
    secure_cookies: bool = False
    session_days: int = 7
    ai_provider: str = "gemini"
    ai_model: str = "gemini-2.5-flash"
    embedding_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    run_worker_in_api: bool = True


settings = Settings()
if len(settings.jwt_secret) < 32:
    raise ValueError("JWT_SECRET must contain at least 32 random characters")
