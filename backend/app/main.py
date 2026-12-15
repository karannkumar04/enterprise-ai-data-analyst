import traceback
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIST
from .errors import AppError
from .routers import datasets, insights

LOCAL = {"localhost", "127.0.0.1", "testserver"}
app = FastAPI(title="Enterprise AI Data Analyst", version="0.1.0")


@app.middleware("http")
async def local_only(request: Request, call_next):
    """There is no sign-in yet, so only pages served from this computer may call the API."""
    origin = request.headers.get("origin")
    host = request.headers.get("host", "").rsplit(":", 1)[0]
    if host not in LOCAL or (origin and urlparse(origin).hostname not in LOCAL):
        return JSONResponse({"error": {"code": "forbidden", "message": "This app only accepts requests from this computer."}}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return JSONResponse({"error": {"code": exc.code, "message": exc.message, **exc.extra}}, status_code=exc.status)


@app.exception_handler(Exception)
async def unexpected(_: Request, exc: Exception):
    traceback.print_exception(exc)
    if type(exc).__module__.startswith("pymysql"):
        return JSONResponse({"error": {"code": "database", "message": "The database isn't available. Check that MySQL is running and that migrations have been applied."}}, status_code=503)
    return JSONResponse({"error": {"code": "unexpected", "message": "Something went wrong on the server. Details are in the backend log."}}, status_code=500)


app.include_router(datasets.router)
app.include_router(insights.router)
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
