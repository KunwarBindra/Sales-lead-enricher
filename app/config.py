from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    census_api_key: str = ""
    fred_api_key: str = ""
    news_api_key: str = ""
    database_url: str = "sqlite:///./leads.db"
    scheduler_timezone: str = "America/New_York"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
