"""Tests run against a separate MySQL database: <DATABASE_URL db name>_test.
It is created at the start of the run and dropped at the end."""

import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from dotenv import dotenv_values
from sqlalchemy import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
_env = dotenv_values(BACKEND_DIR / ".env")
_url = make_url(os.environ.get("DATABASE_URL") or _env["DATABASE_URL"])
TEST_DB_NAME = f"{_url.database}_test"
os.environ["DATABASE_URL"] = _url.set(database=TEST_DB_NAME).render_as_string(hide_password=False)
os.environ["OUTBOX_DISPATCH_ENABLED"] = "false"  # tests call the dispatcher themselves
# A throwaway key for our service tokens (the real one in keys/ is never used by tests).
_key_dir = Path(tempfile.mkdtemp(prefix="screening-test-key-"))
(_key_dir / "screening_private.pem").write_bytes(
    rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
)
os.environ["JWT_PRIVATE_KEY_PATH"] = str(_key_dir / "screening_private.pem")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app import models  # noqa: E402,F401
from app.core.database import Base, SessionLocal, engine, ensure_database_exists, server_url  # noqa: E402
from app.main import app  # noqa: E402
from tests.tokens import use_test_recruitment_keys  # noqa: E402

# People's tokens in tests are signed with a throwaway "Recruitment" key; the service "fetches"
# its public half from a fake JWKS instead of Recruitment.
use_test_recruitment_keys()


@pytest.fixture(scope="session", autouse=True)
def test_database():
    ensure_database_exists()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    server = create_engine(server_url(os.environ["DATABASE_URL"]))
    with server.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS `{TEST_DB_NAME}`"))
    server.dispose()


@pytest.fixture(autouse=True)
def clean_tables():
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
