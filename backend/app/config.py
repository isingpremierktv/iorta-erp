"""Settings read from environment variables or a .env file.

VB6 comparison: this replaces the INI file / registry values the old
programs read at start-up (server name, database, branch number).
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="IORTA_", env_file=".env", extra="ignore")

    database_url: str = "mysql+pymysql://root@127.0.0.1:3306/iorta"
    jwt_secret: str = "dev-only-secret-change-me"
    jwt_hours: int = 14  # a token never outlives one long shift
    branch_id: int | None = None  # set on a branch server; empty at head office
    timezone: str = "Asia/Manila"
    default_idle_minutes: int = 5


settings = Settings()
