# The nightly backup (scripts/db-backup.sh): Postgres' own pg_dump, and restic for the encrypted copy kept elsewhere.
# No older than the database's version (Supabase: 17), or pg_dump refuses.
FROM postgres:17-alpine
COPY --from=restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a /usr/bin/restic /usr/local/bin/restic
