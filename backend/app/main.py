from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.projects import router as projects_router
from app.ws import router as ws_router
from app.storage.db import init_db

app = FastAPI(title="AgentOS Control Plane", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local dev; tighten later
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def _startup():
    init_db()

app.include_router(projects_router, prefix="/api")
app.include_router(ws_router)

@app.get("/health")
def health():
    return {"ok": True}
