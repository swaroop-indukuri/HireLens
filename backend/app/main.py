import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, get_engine
from app.routers import auth, candidates, jobs, org, resumes

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the queue worker. Rows left `running` by a restart go back to `queued` first."""
    worker = None
    if settings.worker_enabled:
        from sqlalchemy.orm import sessionmaker

        from app.storage import build_storage
        from app.worker import Worker

        try:
            worker = Worker(
                sessionmaker(bind=get_engine(), expire_on_commit=False),
                build_storage(settings),
                settings,
            )
            worker.start()
        except Exception:
            # e.g. storage keys not set yet: the API (and /health) must still come up so the
            # problem can be seen and fixed. Uploads then answer "storage is not configured".
            logging.getLogger("hirelens").exception("queue worker not started")
            worker = None
    app.state.worker = worker
    yield
    if worker is not None:
        worker.stop()


app = FastAPI(title="HireLens API", version=settings.app_version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router)
app.include_router(org.router)
app.include_router(jobs.router)
app.include_router(resumes.router)
app.include_router(candidates.router)


@app.get("/health")
def health(response: Response, db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "error"
        response.status_code = 503
    return {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "version": settings.app_version,
    }
