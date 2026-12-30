#!/bin/sh
# Nightly dump of the finode database (the "public" schema: every person's
# books and settings), and an encrypted copy of it kept somewhere else.
# Runs in its own image (scripts/backup.Dockerfile), see compose.yaml.
#
#   BACKUP_DIR        where files go (default /backups)
#   BACKUP_KEEP_DAYS  how long to keep them (default 14)
#   BACKUP_TIME       when to run each night, HH:MM (default 03:00), in FINODE_TIMEZONE (UTC when that is empty)
#   BACKUP_ONCE=1     dump once and exit (used to test)
#   RESTIC_REPOSITORY, RESTIC_PASSWORD, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
#                     where the copy goes, what it is encrypted with and what lets us in there, in restic's own
#                     names (README, "Backups"). Without the first there is no copy.
#
# The people's logins (Supabase Auth's: email addresses and password hashes) are not in this dump, which lies readable on
# the server. They go into the encrypted copy only, straight from the database and never through a file.
set -eu
# A dump cut off halfway is a failure, not a short file.
set -o pipefail

dir="${BACKUP_DIR:-/backups}"
keep="${BACKUP_KEEP_DAYS:-14}"
at="${BACKUP_TIME:-03:00}"
export TZ="${FINODE_TIMEZONE:-UTC}"

# FINODE_DATABASE_URL is a SQLAlchemy URL (postgresql+psycopg://...); pg_dump wants postgresql://.
url=$(printf '%s' "${FINODE_DATABASE_URL:?FINODE_DATABASE_URL is not set}" | sed -E 's#^([a-z]+)\+[a-z0-9]+://#\1://#')

# One JSON object per line, like the API's log. $1 severity, $2 message, $3 more fields.
say() {
    printf '{"timestamp":"%s","severity":"%s","logger":"finode.backup","message":"%s"%s}\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" "${3:-}"
}

dump() {
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    tmp="$dir/.finode-$stamp.sql.gz.partial"
    out="$dir/finode-$stamp.sql.gz"
    if pg_dump --schema=public --no-owner --no-privileges --dbname="$url" | gzip -9 > "$tmp" \
        && gzip -t "$tmp" \
        && [ "$(gzip -dc "$tmp" | grep -c '^CREATE TABLE public.transactions ')" -ge 1 ]; then
        mv "$tmp" "$out"
        say INFO "backup ok" ",\"file\":\"$out\",\"bytes\":$(wc -c < "$out" | tr -d ' ')"
        find "$dir" -name 'finode-*.sql.gz' -mtime "+$keep" -delete
    else
        rm -f "$tmp"
        say ERROR "backup failed"
        return 1
    fi
    [ -z "${RESTIC_REPOSITORY:-}" ] || copy "$out"
}

# The copy off this machine: encrypted here, so whoever keeps it cannot read it. Copies are kept as long as the dumps
# are, which is what the privacy policy promises. Its messages name no secret.
copy() {
    if new_store \
        && restic unlock --quiet \
        && logins \
        && gzip -dc "$1" | restic backup --quiet --host finode --stdin --stdin-filename finode.sql \
        && restic forget --quiet --group-by '' --keep-within "${keep}d" --prune \
        && restic check --quiet --read-data-subset "$(($(date -u +%s) / 86400 % 14 + 1))/14"; then
        say INFO "copied off the server"
    else
        say ERROR "the copy off the server failed"
        return 1
    fi
}

# The logins, before the books: the newest copy in the store stays the books'. restic runs pg_dump itself, so a dump that
# fails halfway is not kept. The database's address goes in by the environment, which other users can't list.
logins() {
    PGDATABASE="$url" restic backup --quiet --host finode --stdin-filename logins.sql --stdin-from-command -- \
        sh -c 'exec pg_dump --data-only --strict-names --no-owner --no-privileges --table=auth.users --table=auth.identities --dbname="$PGDATABASE"'
}

# Makes the store the first time. Only restic's own "there is none" (10) does: anything else is a failure to report.
new_store() {
    found=0
    why=$(restic cat config --quiet 2>&1 > /dev/null) || found=$?
    case "$found" in
        0) ;;
        10) restic init --quiet ;;
        *) printf '%s\n' "$why" >&2; return "$found" ;;
    esac
}

mkdir -p "$dir"
if [ "${BACKUP_ONCE:-}" = 1 ]; then dump; exit; fi

while true; do
    now=$(date +%s)
    next=$(date -d "$(date +%F) $at" +%s)
    [ "$next" -gt "$now" ] || next=$(date -d "$(date -d "@$((now + 86400))" +%F) $at" +%s)
    say INFO "next backup" ",\"at\":\"$(date -d "@$next" +%Y-%m-%dT%H:%M:%S%z)\""
    sleep $((next - now))
    dump || true
done
