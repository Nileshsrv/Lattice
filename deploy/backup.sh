#!/usr/bin/env sh
# Consistent backup of the Lattice data volume (SQLite online backup + objects).
# Usage on the server:  sh deploy/backup.sh /path/to/backups
# Schedule nightly with cron, and copy the archive off the server.
set -eu
DEST="${1:-./backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$DEST"
docker compose exec -T lattice python -c "
import sqlite3
src = sqlite3.connect('/data/lattice.db'); dst = sqlite3.connect('/data/backup.db')
src.backup(dst); dst.close(); src.close()
"
docker compose exec -T lattice tar -C /data -czf - backup.db objects > "$DEST/lattice-$STAMP.tar.gz"
docker compose exec -T lattice rm -f /data/backup.db
# Keep the 14 most recent archives.
ls -1t "$DEST"/lattice-*.tar.gz | tail -n +15 | xargs -r rm -f
echo "backup written: $DEST/lattice-$STAMP.tar.gz"
