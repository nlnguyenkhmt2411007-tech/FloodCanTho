"""Production-only ASGI entrypoint; keep existing FastAPI app and middleware."""
import os
from pathlib import Path
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Match

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
COMMUNITY = ROOT / "data" / "community"

def mounted(path):
    # Linux bind mounts may share the parent's device ID.
    if os.path.ismount(path):
        return True
    try:
        return any(line.split()[4] == str(path) for line in
                   Path("/proc/self/mountinfo").read_text().splitlines())
    except (OSError, IndexError):
        return False

if os.environ.get("APP_ENV", "").strip().lower() != "production":
    raise RuntimeError("APP_ENV=production is required for this entrypoint")
from backend import cloud_storage
if cloud_storage.enabled():
    if os.environ.get("FCT_DATABASE_BACKEND", "").strip().lower() != "postgres":
        raise RuntimeError("Cloud Storage requires PostgreSQL in production")
    cloud_storage.bucket_info()
else:
    if not mounted(COMMUNITY):
        raise RuntimeError("Persistent volume must be mounted at /app/data/community")
    if not os.access(COMMUNITY, os.W_OK):
        raise RuntimeError("Persistent volume is not writable")
if not (DIST / "index.html").is_file():
    raise RuntimeError("Frontend build missing")
for period in (2, 5, 10, 20, 50, 100):
    if not (ROOT / "data" / "raw" / f"{period}years.tif").is_file():
        raise RuntimeError(f"Missing raster: {period}years.tif")
for name in ("decision_tree_classifier_v2.joblib", "random_forest_classifier_v2.joblib", "extra_trees_classifier_v2.joblib"):
    if not (ROOT / "models" / name).is_file():
        raise RuntimeError(f"Missing model: {name}")

from backend.main import app as api_app

async def app(scope, receive, send):
    if scope["type"] != "http" or scope.get("method") not in ("GET", "HEAD"):
        return await api_app(scope, receive, send)
    path = scope.get("path", "/")
    if path == "/healthz":
        return await JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})(scope, receive, send)
    if path == "/api" or path.startswith("/api/") or path in ("/docs", "/redoc", "/openapi.json") or path.startswith(("/docs/", "/redoc/")):
        return await api_app(scope, receive, send)
    if path != "/":
        # Preserve all existing non-root backend routes and method handling.
        for route in api_app.router.routes:
            match, _ = route.matches(scope)
            if match != Match.NONE:
                return await api_app(scope, receive, send)
    target = (DIST / path.lstrip("/")).resolve()
    if not target.is_relative_to(DIST.resolve()):
        return await JSONResponse({"detail": "Not found"}, status_code=404)(scope, receive, send)
    if target.is_file():
        cache = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
        return await FileResponse(target, headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})(scope, receive, send)
    # SPA routes use extensionless paths. Missing static assets are real 404s.
    if path.startswith("/assets/") or Path(path).suffix:
        return await JSONResponse({"detail": "Not found"}, status_code=404)(scope, receive, send)
    return await FileResponse(DIST / "index.html", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})(scope, receive, send)
