"""
Configuration module for loading and validating environment variables.
"""
from pydantic_settings import BaseSettings
from pydantic import Field, validator
from typing import Optional
import os


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # GitHub Configuration
    github_token: str = Field(..., env="GITHUB_TOKEN")
    github_webhook_secret: str = Field(..., env="GITHUB_WEBHOOK_SECRET")
    
    # Lyzr Configuration
    lyzr_api_key: str = Field(..., env="LYZR_API_KEY")
    lyzr_user_id: str = Field(..., env="LYZR_USER_ID")
    lyzr_agent_id: str = Field(..., env="LYZR_AGENT_ID")
    lyzr_base_url: str = Field(
        default="https://agent-prod.studio.lyzr.ai/v3/inference",
        env="LYZR_BASE_URL"
    )
    
    # Application Security
    secret_key: str = Field(..., env="SECRET_KEY")
    
    # Server Configuration
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    environment: str = Field(default="development", env="ENVIRONMENT")
    workers: int = Field(default=1, env="WORKERS")
    
    # Database Configuration
    database_url: str = Field(
        default="sqlite:///./pr_reviews.db",
        env="DATABASE_URL"
    )
    
    # Application Settings
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    max_diff_size: int = Field(default=10000, env="MAX_DIFF_SIZE")
    rate_limit_per_minute: int = Field(default=60, env="RATE_LIMIT_PER_MINUTE")
    allowed_origins: str = Field(
        default="http://localhost:3000,http://localhost:8000",
        env="ALLOWED_ORIGINS"
    )
    
    # Optional: Redis
    redis_url: Optional[str] = Field(default=None, env="REDIS_URL")
    
    @validator("allowed_origins")
    def parse_origins(cls, v):
        """Parse comma-separated origins into a list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v
    
    @validator("log_level")
    def validate_log_level(cls, v):
        """Validate log level."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            raise ValueError(f"Invalid log level. Must be one of {valid_levels}")
        return v.upper()
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Singleton instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get or create settings instance."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


# Export settings instance
settings = get_settings()
