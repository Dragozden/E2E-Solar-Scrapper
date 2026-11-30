"""Cooperative, session-scoped guard for Soltech network entrypoints.

All participants must connect to the same PostgreSQL database. This is not a
lease or a guarantee against loss of the database session during HTTP I/O.
"""
from contextlib import contextmanager

# Fixed signed int32 pair; independent of Python's randomized hash().
LOCK_KEY = (1397705807, 1)


class SourceBusy(RuntimeError):
    """Another cooperating process owns the source lock."""


@contextmanager
def source_access(*, connect=None):
    """Acquire without waiting; close the dedicated session on every exit."""
    if connect is None:
        from scraper.load import get_connection
        connect = get_connection
    conn = connect()
    try:
        conn.autocommit = True
        row = conn.execute(
            "SELECT pg_try_advisory_lock(%s, %s)", LOCK_KEY
        ).fetchone()
        if row is None or row[0] is not True:
            raise SourceBusy("SOLAR_SOURCE_BUSY: another scraper owns the source lock")
        print("SOLAR_SOURCE_LOCK_ACQUIRED", flush=True)
        yield conn
    finally:
        # Closing the PostgreSQL session releases all its session locks, even
        # on exceptions. Never unlock using a different connection.
        conn.close()


if __name__ == "__main__":
    import argparse
    import time

    parser = argparse.ArgumentParser(description="DB-only shared lock probe; no HTTP")
    parser.add_argument("--hold-seconds", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.hold_seconds <= 60:
        parser.error("hold seconds must be 0..60")
    try:
        with source_access():
            time.sleep(args.hold_seconds)
        print("SOLAR_SOURCE_LOCK_RELEASED", flush=True)
    except SourceBusy as exc:
        print(str(exc), flush=True)
        raise SystemExit(1) from None
