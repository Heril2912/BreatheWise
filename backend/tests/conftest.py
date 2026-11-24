from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.modules.households.models
import app.modules.identity.models
import app.modules.planner.models  # noqa: F401
import app.ai.models  # noqa: F401
from app.core.database import Base, get_db
from app.core.rate_limit import auth_rate_limiter, recovery_rate_limiter
from app.main import app as fastapi_app

# Isolated in-memory SQLite for tests
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function")
def db_session() -> Generator[Session]:
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient]:
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = override_get_db
    # Reset rate limiters before test
    auth_rate_limiter.reset()
    recovery_rate_limiter.reset()

    with TestClient(fastapi_app, base_url="http://localhost:8000") as c:
        yield c

    fastapi_app.dependency_overrides.clear()
