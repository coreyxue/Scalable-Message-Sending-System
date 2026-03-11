from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # MySQL
    mysql_host: str = "mysql"
    mysql_port: int = 3306
    mysql_user: str = "msg"
    mysql_password: str = "msg"
    mysql_db: str = "messaging"

    # Redis
    redis_url: str = "redis://redis:6379"

    # Kafka
    kafka_bootstrap: str = "kafka:9092"

    # JWT
    jwt_secret: str = "dev-secret-change-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_expire_seconds: int = 86400  # 24 hours

    # Rate limiting (gateway)
    rate_limit_capacity: int = 20
    rate_limit_refill_rate: int = 5  # tokens per second

    # Archiver
    gcs_bucket: str = "msg-archive"
    archive_older_than_days: int = 100

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
