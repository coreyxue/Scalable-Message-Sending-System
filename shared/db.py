import aiomysql

from shared.config import settings


async def create_pool() -> aiomysql.Pool:
    """Create and return an aiomysql connection pool using shared settings."""
    return await aiomysql.create_pool(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        db=settings.mysql_db,
        charset="utf8mb4",
        autocommit=True,
        minsize=2,
        maxsize=10,
    )
