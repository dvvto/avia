"""Configuration management for Flight Service."""

import os
from typing import Optional
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration loaded from environment variables."""

    # Database Configuration
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://flight_user:flight_pass@localhost:5432/flight_db"
    )

    # Redis Configuration
    REDIS_URL: str = os.getenv(
        "REDIS_URL",
        "redis://localhost:6379/0"
    )

    # JWT Configuration
    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    JWT_ALGORITHM: str = "HS256"

    # gRPC Server Configuration
    GRPC_PORT: int = int(os.getenv("GRPC_PORT", "50051"))
    GRPC_MAX_WORKERS: int = int(os.getenv("GRPC_MAX_WORKERS", "10"))

    # Logging Configuration
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Cache TTL Configuration (in seconds)
    CACHE_TTL_FLIGHT: int = 300  # 5 minutes
    CACHE_TTL_SEARCH: int = 600  # 10 minutes

    @classmethod
    def validate(cls) -> None:
        """Validate required configuration."""
        if not cls.JWT_SECRET:
            raise ValueError("JWT_SECRET environment variable is required")
        if not cls.DATABASE_URL:
            raise ValueError("DATABASE_URL environment variable is required")
        if not cls.REDIS_URL:
            raise ValueError("REDIS_URL environment variable is required")


# Global configuration instance
config = Config()
