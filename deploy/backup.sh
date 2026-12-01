#!/bin/sh
set -eu
umask 077
: "${BACKUP_DIR:?请指定受保护的备份目录}"
dest="$BACKUP_DIR/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"
mkdir "$dest"
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$dest/database.dump"
docker compose exec -T app sh -c 'cd /data && tar cf - .' > "$dest/private.tar"
(cd "$dest" && sha256sum database.dump private.tar > SHA256SUMS)
echo "$dest"
