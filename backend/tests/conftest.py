import io
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pymongo import MongoClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

os.environ["MONGODB_DB_NAME"] = "qcivic_test_db"
os.environ["SMTP_HOST"] = ""
os.environ["MAIL_SERVER"] = ""

from app.config import settings  # noqa: E402
settings.MONGODB_DB_NAME = "qcivic_test_db"
settings.SMTP_HOST = ""
settings.MAIL_SERVER = ""

import app.database as app_db  # noqa: E402
from app.mongo_odm import MongoSession, ensure_mongo_indexes  # noqa: E402

test_mongo_client = MongoClient(settings.MONGODB_URI, tz_aware=True, serverSelectionTimeoutMS=5000)
test_mongo_db = test_mongo_client["qcivic_test_db"]
app_db.mongo_client = test_mongo_client
app_db.mongo_db = test_mongo_db
app_db.SessionLocal = lambda: MongoSession(test_mongo_db)

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402


def override_get_db():
    db = MongoSession(test_mongo_db)
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    test_mongo_client.drop_database("qcivic_test_db")
    from app import models  # noqa: F401
    ensure_mongo_indexes(test_mongo_db)
    db = MongoSession(test_mongo_db)
    try:
        seed_database(db, full_synthetic=True)
    finally:
        db.close()
    yield
    test_mongo_client.drop_database("qcivic_test_db")
    test_mongo_client.close()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def auth_header(client: TestClient, email: str, password: str = "Qcivic@123") -> dict:
    resp = client.post("/api/v1/auth/login", json={"identifier": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_test_image_bytes(color=(120, 90, 70), draw_circle=True) -> bytes:
    img = Image.new("RGB", (240, 180), color)
    draw = ImageDraw.Draw(img)
    if draw_circle:
        draw.ellipse((60, 40, 180, 140), fill=(40, 40, 45), outline=(220, 200, 150), width=4)
        draw.rectangle((10, 10, 50, 50), fill=(200, 180, 120))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()
