#!/bin/sh
# Starts a throwaway Postgres with 10,000 users
set -e
mkdir -p /data && chown postgres /data
run() { setpriv --reuid=postgres --regid=postgres --clear-groups "$@"; }
run initdb -D /data -U bench -A trust >/dev/null
echo "host all all all trust" >> /data/pg_hba.conf
run pg_ctl -D /data -w start >/dev/null
psql -q -U bench -h 127.0.0.1 postgres <<SQL
CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL);
INSERT INTO users SELECT i, 'user ' || i, 'user' || i || '@example.com' FROM generate_series(1, 10000) i;
ANALYZE users;
SQL
run pg_ctl -D /data -w stop >/dev/null
exec setpriv --reuid=postgres --regid=postgres --clear-groups postgres -D /data -c listen_addresses='*'
