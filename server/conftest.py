import os
import sys
import tempfile
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

# Must be set before any lattice import so DB and object store land in a
# throwaway directory, never in the developer's var/.
os.environ.setdefault("LATTICE_DATA_DIR", tempfile.mkdtemp(prefix="lattice-test-"))
# The suite registers many users from one client address; the production auth
# rate limit is exercised by its own test with a dedicated limiter instance.
os.environ.setdefault("LATTICE_AUTH_RATE_LIMIT", "100000")
