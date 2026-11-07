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
SEED_DIR = BACKEND_DIR / "seed"

_env = dotenv_values(BACKEND_DIR / ".env")
_url = make_url(os.environ.get("DATABASE_URL") or _env["DATABASE_URL"])
TEST_DB_NAME = f"{_url.database}_test"
os.environ["DATABASE_URL"] = _url.set(database=TEST_DB_NAME).render_as_string(hide_password=False)
# A throwaway token signing key for this run (the real one in keys/ is never used by tests).
_key_dir = Path(tempfile.mkdtemp(prefix="jwt-test-key-"))
(_key_dir / "jwt_private.pem").write_bytes(
    rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
)
os.environ["JWT_PRIVATE_KEY_PATH"] = str(_key_dir / "jwt_private.pem")
# Tests call the outbox dispatcher themselves; no background loop.
os.environ["OUTBOX_DISPATCH_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app import models  # noqa: E402,F401
from app.core.database import Base, SessionLocal, engine, ensure_database_exists, server_url  # noqa: E402
from app.core.context import request_context  # noqa: E402
from app.core.rbac import ADMIN_ROLE  # noqa: E402
from app.main import app  # noqa: E402
from app.services.role_access.role_service import RoleService  # noqa: E402
from app.services.user.user_service import UserService  # noqa: E402

ADMIN_ID = "ADMIN001"
ADMIN_PASSWORD = "admin-pass-123"


def run_seed_files(*folders: str) -> None:
    """Execute seed/<folder>/*.sql in name order, like a DBA would."""
    for folder in folders:
        for path in sorted((SEED_DIR / folder).glob("*.sql")):
            lines = [line for line in path.read_text().splitlines() if not line.strip().startswith("--")]
            with engine.begin() as conn:
                for statement in "\n".join(lines).split(";"):
                    if statement.strip():
                        conn.exec_driver_sql(statement)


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


@pytest.fixture
def admin_headers(client, db):
    """Seed role_access data from SQL, then log in as a fresh ADMIN user."""
    run_seed_files("role_access")
    with request_context("SYSTEM"):
        UserService(db).create_user("Admin", ADMIN_ID, ADMIN_PASSWORD)
        roles = RoleService(db)
        roles.set_user_roles(ADMIN_ID, [roles.get_role_by_name(ADMIN_ROLE).id])

    response = client.post("/api/v1/auth/signin", json={"employee_id": ADMIN_ID, "password": ADMIN_PASSWORD})
    assert response.status_code == 200, response.json()
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}
