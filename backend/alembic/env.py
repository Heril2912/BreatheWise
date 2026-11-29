import os
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from alembic import context

# Add backend directory to sys.path so app modules can be imported
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.database import DATABASE_URL, engine, normalize_psycopg_url

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

import app.modules.households.models
import app.modules.identity.models
import app.modules.planner.models  # noqa: F401
import app.ai.models  # noqa: F401
from app.core.database import Base

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = DATABASE_URL.render_as_string(hide_password=False).replace("%", "%%")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    Uses DIRECT_DATABASE_URL when set (recommended for Neon unpooled migrations),
    otherwise falls back to the configured runtime engine.
    """
    direct_url = os.getenv("DIRECT_DATABASE_URL", "").strip()
    if direct_url:
        mig_url = normalize_psycopg_url(direct_url)
        connect_args: dict[str, object] = {"connect_timeout": 10}
        if (
            mig_url.host
            and mig_url.host not in ("localhost", "127.0.0.1", "::1")
            and "sslmode" not in mig_url.query
        ):
            connect_args["sslmode"] = "require"
        mig_engine = create_engine(
            mig_url,
            poolclass=NullPool,
            connect_args=connect_args,
        )
        try:
            with mig_engine.connect() as connection:
                context.configure(connection=connection, target_metadata=target_metadata)
                with context.begin_transaction():
                    context.run_migrations()
        finally:
            mig_engine.dispose()
        return

    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
