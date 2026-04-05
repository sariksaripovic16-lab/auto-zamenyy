from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    BOT_TOKEN: str
    PROXY_URL: str = ""            # socks5://user:pass@host:port или http://host:port
    CHECK_INTERVAL: int = 12
    MAX_SEND_RATE: int = 20


settings = Settings()