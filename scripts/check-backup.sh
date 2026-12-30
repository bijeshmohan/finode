#!/usr/bin/env bash
# Take a backup the way the `backup` service does and get it back: a database is dumped, its encrypted copy is stored,
# the database is lost, and it is restored from the copy alone. Also what goes wrong: a dump cut off halfway, a store
# that is damaged, a wrong password. Needs Docker. Usage: scripts/check-backup.sh
set -euo pipefail

IMAGE="finode-backup:check"
DB="finode-backup-db-$$"
STORE="finode-backup-store-$$"
FILES="finode-backup-files-$$"
URL="postgresql+psycopg://postgres:check@127.0.0.1/postgres"
SECRET="Dr Rao 4512.75"

cd "$(dirname "$0")/.."

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

docker build -q -t "$IMAGE" -f scripts/backup.Dockerfile scripts >/dev/null
docker run -d --rm --name "$DB" -e POSTGRES_PASSWORD=check postgres:17-alpine >/dev/null
trap 'docker rm -f "$DB" >/dev/null 2>&1; docker volume rm "$STORE" "$FILES" >/dev/null 2>&1 || true' EXIT
# As compose.yaml runs it: not root, with only its two folders to write to.
docker run --rm -v "$STORE:/store" -v "$FILES:/backups" "$IMAGE" chown 1000:1000 /store /backups
in_backup() { # docker's own options, then "--", then the command
  local options=()
  while [ "$1" != -- ]; do options+=("$1"); shift; done
  shift
  docker run --rm --network "container:$DB" --user 1000:1000 --entrypoint "$1" -e BACKUP_ONCE=1 \
    -e FINODE_DATABASE_URL="$URL" -e RESTIC_REPOSITORY=/store/finode -e RESTIC_PASSWORD=right \
    -e RESTIC_CACHE_DIR=/tmp/restic -v "$PWD/scripts/db-backup.sh:/backup.sh:ro" \
    -v "$STORE:/store" -v "$FILES:/backups" ${options[@]+"${options[@]}"} "$IMAGE" "${@:2}"
}
backup() { in_backup "$@" -- /bin/sh /backup.sh 2>&1; }
sql() { docker exec -i "$DB" psql -h 127.0.0.1 -U postgres -v ON_ERROR_STOP=1 -qAt "$@"; }
copies() { in_backup -- restic snapshots --path /finode.sql --json | grep -o '"short_id"' | wc -l | tr -d ' '; }
dumps() { in_backup -- /bin/sh -c 'ls -A /backups | wc -l' | tr -d ' '; }

for _ in $(seq 1 60); do sql -c 'select 1' >/dev/null 2>&1 && break; sleep 0.5; done
sql -c "create table transactions (id int primary key, payee text);
        insert into transactions select n, '$SECRET' from generate_series(1, 5000) n;
        create schema auth;
        create table auth.users (id int primary key, email text, encrypted_password text);
        create table auth.identities (id int primary key, user_id int references auth.users);
        insert into auth.users values (1, 'asha@example.com', 'a-password-hash'); insert into auth.identities values (7, 1);"

# Without a place for the copy it is only the dump, as before.
said=$(backup -e RESTIC_REPOSITORY=) || fail "the dump alone: $said"
[[ $said == *'"backup ok"'* && $said != *"copied"* ]] || fail "the dump alone said: $said"

# Left running, it waits for BACKUP_TIME where finode's people live (here 3 AM in India, five and a half hours ahead).
said=$(in_backup --init -e BACKUP_ONCE= -e FINODE_TIMEZONE=Asia/Kolkata -- timeout 3 /bin/sh /backup.sh 2>&1) || true
now=$(date +%s)
next=$(((now + 19800 - 10800) / 86400 * 86400 + 86400 + 10800 - 19800))
[[ $said == *'"next backup"'*"T03:00:00+0530"* ]] || fail "waiting said: $said"
at=$(sed -n 's/.*"at":"\([^"]*\)".*/\1/p' <<<"$said")
[ "$(python3 -c 'import datetime, sys; print(int(datetime.datetime.fromisoformat(sys.argv[1]).timestamp()))' "$at")" = "$next" ] ||
  fail "it waits until $at"

# The first copy makes the store, the next one uses it.
for n in 1 2; do
  said=$(backup) || fail "copy $n: $said"
  [[ $said == *'"backup ok"'* && $said == *'"copied off the server"'* && $said != *Fatal* ]] || fail "copy $n said: $said"
  [ "$(copies)" = "$n" ] || fail "$(copies) copies after $n"
  sleep 1
done
for word in "Dr Rao" asha@example.com; do
  if in_backup -- grep -rqF "$word" /store; then fail "the copy can be read without the password"; fi
done
# The logins are in the copy only, never in the readable dump on the server.
if in_backup -- /bin/sh -c 'gzip -dc /backups/*.gz | grep -q asha@example.com'; then fail "the dump on the server has the logins"; fi

# Copies older than BACKUP_KEEP_DAYS go, whichever container made them.
in_backup -- /bin/sh -c 'echo old | restic backup -q --host another --time "2020-01-01 00:00:00" --stdin --stdin-filename finode.sql'
said=$(backup) || fail "with an old copy: $said"
[ "$(copies)" = 3 ] || fail "an old copy was kept: $(copies)"

# A dump that is cut off halfway is not kept and not copied.
before=$(dumps)
broken=$(mktemp -d)
printf '#!/bin/sh\necho "CREATE TABLE public.transactions ("\nexit 1\n' >"$broken/pg_dump"
chmod 755 "$broken" "$broken/pg_dump"
if said=$(backup -v "$broken/pg_dump:/usr/local/bin/pg_dump:ro"); then fail "a dump cut off halfway passed: $said"; fi
[[ $said == *'"severity":"ERROR"'*'"backup failed"'* ]] || fail "a dump cut off halfway said: $said"
[ "$(dumps)" = "$before" ] && [ "$(copies)" = 3 ] || fail "a dump cut off halfway was kept"
rm -r "$broken"

# A wrong password is said, and never starts a second store over the first.
if said=$(backup -e RESTIC_PASSWORD=wrong); then fail "a wrong password passed: $said"; fi
[[ $said == *'"backup ok"'*'"severity":"ERROR"'*'"the copy off the server failed"'* ]] || fail "a wrong password said: $said"

# Logins that can't be read fail the copy: they would be missed only on the day they are needed.
sql -c 'alter table auth.users rename to elsewhere'
if said=$(backup); then fail "a copy without the logins passed: $said"; fi
[[ $said == *'"the copy off the server failed"'* ]] || fail "a copy without the logins said: $said"
sql -c 'alter table auth.elsewhere rename to users'

# The database is lost, and comes back from the copy alone: the logins first, since the books point to them.
was=$(sql -c 'select count(*), md5(string_agg(id || payee, chr(44) order by id)) from transactions')
sql -c 'drop schema public cascade; delete from auth.identities; delete from auth.users'
in_backup -- restic dump --quiet --path /logins.sql latest logins.sql | sql >/dev/null
[ "$(sql -c 'select email, encrypted_password, i.id from auth.users u join auth.identities i on i.user_id = u.id')" = \
  "asha@example.com|a-password-hash|7" ] || fail "the logins did not come back"
in_backup -- restic dump --quiet latest finode.sql | sql >/dev/null
[ "$(sql -c 'select count(*), md5(string_agg(id || payee, chr(44) order by id)) from transactions')" = "$was" ] ||
  fail "what came back is not what was lost"

# A store that lost its data is noticed the next night.
in_backup -- /bin/sh -c 'find /store/finode/data -type f -exec rm -f {} +'
if said=$(backup); then fail "a damaged store passed: $said"; fi
[[ $said == *'"the copy off the server failed"'* ]] || fail "a damaged store said: $said"

echo "backup: all checks passed"
