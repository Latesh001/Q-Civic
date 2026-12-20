from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .auth import decode_access_token
from .config import settings
from .database import SessionLocal, init_mongo_db
from .routers import admin, auth, complaints, departments, field, gis, notifications, quantum, simulation, waste_iot
from .seed import seed_database
from .services.notification_service import ws_manager
from .services.storage import ensure_upload_dir
from quantum_engine.qml_classifier import qml_verifier


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_upload_dir()
    init_mongo_db()
    db = SessionLocal()
    try:
        seed_database(db, full_synthetic=False)
    finally:
        db.close()
    # Pre-train QML fidelity kernel once at startup so complaint requests stay fast
    try:
        qml_verifier.train_and_benchmark()
    except Exception:
        pass
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Quantum-Enabled Smart Civic Issue Resolution & Municipal Resource Optimization System",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ensure_upload_dir()
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

for r in (
    auth.router,
    complaints.router,
    departments.router,
    field.router,
    admin.router,
    waste_iot.router,
    quantum.router,
    gis.router,
    notifications.router,
    simulation.router,
):
    app.include_router(r, prefix=settings.API_PREFIX)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "q-civic-backend"}


@app.websocket("/ws/notifications")
async def websocket_notifications(websocket: WebSocket, token: str | None = None):
    user_id = None
    if token:
        try:
            payload = decode_access_token(token)
            user_id = int(payload["sub"])
        except Exception:
            user_id = None
    await ws_manager.connect(websocket, user_id=user_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, user_id=user_id)
