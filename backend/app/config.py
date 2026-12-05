from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./mindvault.db"
    jwt_secret: str
    frontend_origin: str = "http://localhost:3000"
    secure_cookies: bool = False
    ai_provider: str = "openai"
    ai_model: str = "gpt-4.1-mini"
    openai_api_key: str = ""
    gemini_api_key: str = ""


settings = Settings()
if len(settings.jwt_secret) < 32:
    raise ValueError("JWT_SECRET must contain at least 32 random characters")
