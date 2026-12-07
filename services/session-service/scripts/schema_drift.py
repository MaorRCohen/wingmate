"""The drift check: the live session schema against 001_baseline. Read-only.

Run it on the server, where the session schema lives:
    docker compose exec session-service python scripts/schema_drift.py

It writes nothing: the transaction is read-only, enforced by Postgres. It prints every difference
from the baseline and whether a revision after 001 explains it (app/schema_snapshot.py).

Exit codes: 0 when every difference is one a later revision adds (or there is none); 1 when some
difference is not covered by one; 2 when the check could not run (no DATABASE_URL, no connection).
Nothing printed here includes the database URL.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import database_url_from_env, make_engine  # noqa: E402
from app.schema_snapshot import (  # noqa: E402
    SNAPSHOT_PATH,
    compare,
    describe,
    read_only_transaction,
    recorded_revision,
)


def main() -> int:
    baseline = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    try:
        engine = make_engine(database_url_from_env())
        with read_only_transaction(engine) as connection:
            live = describe(connection)
            revision = recorded_revision(connection)
        engine.dispose()
    except Exception as exc:  # the error type only: connection errors can carry the host
        print(f"The check could not read the session schema: {type(exc).__name__}", file=sys.stderr)
        return 2

    print(f"Session schema revision: {revision or 'none (no version table)'}")
    differences = compare(baseline, live)
    if not differences:
        print("No difference from 001_baseline.")
    for difference in differences:
        label = "covered by a revision" if difference.covered else "NOT covered by a revision"
        print(f"{label}: {difference.text}")
    return 1 if any(not difference.covered for difference in differences) else 0


if __name__ == "__main__":
    sys.exit(main())
