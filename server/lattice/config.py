import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = Path(os.environ.get("LATTICE_DATA_DIR", REPO_ROOT / "var"))
OBJECTS_DIR = DATA_DIR / "objects"
DB_PATH = DATA_DIR / "lattice.db"

SAMPLE_DATA_DIR = REPO_ROOT / "sample_data"

# --- Deployment settings (all from the environment; see .env.example) -------
ENV = os.environ.get("LATTICE_ENV", "development")
IS_PRODUCTION = ENV == "production"
# Built SPA to serve from the API origin (production). Unset/missing = API only.
FRONTEND_DIST = Path(os.environ.get("LATTICE_FRONTEND_DIST", REPO_ROOT / "frontend" / "dist"))
# Public origin(s), e.g. "https://lattice.example.cv"; used for the CSRF origin
# check. Comma-separated. Empty in development = same-host check only.
PUBLIC_ORIGINS = [o.strip().rstrip("/") for o in os.environ.get("LATTICE_PUBLIC_ORIGIN", "").split(",") if o.strip()]
# Sign-up policy: open, closed, or gated by an invite code.
ALLOW_SIGNUP = os.environ.get("LATTICE_ALLOW_SIGNUP", "true").lower() in ("1", "true", "yes")
SIGNUP_CODE = os.environ.get("LATTICE_SIGNUP_CODE", "")
COOKIE_SECURE = os.environ.get("LATTICE_COOKIE_SECURE", "true" if IS_PRODUCTION else "false").lower() in ("1", "true", "yes")
# Auth rate limit: attempts per IP per window.
AUTH_RATE_LIMIT = int(os.environ.get("LATTICE_AUTH_RATE_LIMIT", "10"))
AUTH_RATE_WINDOW_SECONDS = int(os.environ.get("LATTICE_AUTH_RATE_WINDOW", "60"))

# MVP policy ceilings (architecture.md §8.2)
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_PROJECT_BYTES = 1024 * 1024 * 1024

SESSION_TTL_HOURS = 24 * 14

# Run execution limits (DR-4): wall-clock per category, RSS cap enforced by a
# watchdog that polls the worker process (works on Windows, unlike rlimits).
RUN_TIMEOUT_SECONDS = {"instant": 20, "long-running": 180}
RUN_MEMORY_LIMIT_MB = int(os.environ.get("LATTICE_RUN_MEMORY_LIMIT_MB", "1536"))


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OBJECTS_DIR.mkdir(parents=True, exist_ok=True)


def db_url() -> str:
    return f"sqlite:///{DB_PATH}"
