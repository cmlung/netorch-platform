"""
Database configuration and session management
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.config import settings

# NullPool is required because this engine is shared by FastAPI and Celery workers.
# Celery prefork workers create a new asyncio event loop per task (via run_async),
# and QueuePool connections are bound to the event loop that created them.
# Reusing a pooled connection on a different event loop causes hangs or errors.
# NullPool creates a fresh connection for each use and disposes it immediately.
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    poolclass=NullPool,
)

# Create async session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# Base class for all models
class Base(DeclarativeBase):
    """Base class for all database models"""

    pass


# Dependency for FastAPI
async def get_db() -> AsyncGenerator[AsyncSession]:
    """
    Database session dependency for FastAPI endpoints.

    Yields:
        AsyncSession: Database session

    Example:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Item))
            return result.scalars().all()
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# Helper function to initialize database
async def init_db() -> None:
    """
    Initialize database tables.
    This should only be used in development/testing.
    In production, use Alembic migrations.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# Helper function to close database connections
async def close_db() -> None:
    """Close all database connections"""
    await engine.dispose()
