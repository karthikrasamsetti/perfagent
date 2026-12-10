# Your PerfAgent database

[Back to PerfAgent](../../README.md) · [Local setup](local-setup.md) · [Operations reference](../reference/operations.md#database--sqlite-or-postgres)

PerfAgent keeps everything in one database: projects, plans, scripts, runs, reports, baselines, audit history, AI traces, saved integration details, and planning conversations.

## Where your data lives

| Setup | Set in `.env` | Where the data is | Use it for |
| --- | --- | --- | --- |
| **SQLite** (default) | Nothing; leave `DATABASE_URL` commented out | `perfagent.db` and `perfagent_chat.db` in the folder you start the app from | Working on your own machine |
| **PostgreSQL** | `DATABASE_URL=postgresql://user:password@host:5432/perfagent` | The Postgres database you name | A shared team instance or a hosted deployment |

Always start the app from the repository root. With SQLite, starting it from another folder creates a new, empty `perfagent.db` there, and your projects seem to disappear.

## Check which database is in use

With the app running, open <http://127.0.0.1:8080/api/health>:

```json
{"status": "ok", "database": {"backend": "sqlite", "host": "", "name": "perfagent.db",
  "schema_revision": "0015_organizations", "schema_up_to_date": true}}
```

`backend` is `sqlite` or `postgresql`. `schema_up_to_date` should be `true`.

## After you pull new code

Restart the app. Schema changes are Alembic migrations in `src/perfagent/db/migrations/`, and the app applies them on startup. There is nothing to run by hand, and your data is kept.

If you switch to an older branch after a newer branch has updated the schema, the older code may not start against that database. Keep one database per line of work:

```ini
# .env
DATABASE_URL=sqlite:///perfagent-develop.db
```

## Use a shared PostgreSQL database

1. Create an empty database and a user that owns it.

   ```sql
   CREATE USER perfagent WITH PASSWORD 'choose-a-password';
   CREATE DATABASE perfagent OWNER perfagent;
   ```

2. Add the URL to `.env`. URL-encode special characters in the password, for example `@` becomes `%40`.

   ```ini
   DATABASE_URL=postgresql://perfagent:choose-a-password@localhost:5432/perfagent
   ```

3. Restart the app. It creates every table on first start. Then check `/api/health` shows `"backend": "postgresql"`.

Connect as an ordinary role that owns the database, not a superuser: superusers skip the row-level security that keeps organizations apart. A new Postgres database starts empty. Data in an existing `perfagent.db` is not copied. To go back to SQLite, comment the line out again. Connection pooling, time zones and other details are in the [operations reference](../reference/operations.md#database--sqlite-or-postgres).

## Back up and reset

| Task | SQLite | PostgreSQL |
| --- | --- | --- |
| Back up | Stop the app, then copy `perfagent.db` and `perfagent_chat.db` | `pg_dump perfagent > perfagent-backup.sql` |
| Restore | Stop the app and copy the files back | `psql perfagent < perfagent-backup.sql` into an empty database |
| Start fresh | Stop the app and delete both files; they are recreated on the next start | Drop and recreate the database |

## Your data is safe from the test suite

- `pytest` never touches the database in `.env`. Each test uses its own temporary SQLite file.
- To run the suite against Postgres, set `PERFAGENT_TEST_DATABASE_URL` in your shell (not in `.env`) to a **separate, empty** database owned by an **ordinary role** (not a superuser), so row-level security is tested. Each test gets its own schema, which is removed afterwards.
- The browser checks (`tests/ui_smoke.cjs`) use mocked APIs and no database.
- `*.db`, `*.sqlite` and `.env` are ignored by Git, so local data and passwords are never committed.
