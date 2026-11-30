"""Offline tests for the shared lock protocol; no actual DB or HTTP."""
import pytest
from scraper.source_access import LOCK_KEY, SourceBusy, source_access


class FakeConnection:
    def __init__(self, row=(True,), failure=None):
        self.row = row
        self.failure = failure
        self.autocommit = False
        self.closed = False
        self.calls = []

    def execute(self, query, args):
        self.calls.append((query, args))
        assert self.autocommit
        if self.failure:
            raise self.failure
        return self

    def fetchone(self):
        return self.row

    def close(self):
        self.closed = True


def test_lock_acquired_until_context_exits():
    conn = FakeConnection()
    with source_access(connect=lambda: conn) as active:
        assert active is conn and not conn.closed
        assert conn.calls == [("SELECT pg_try_advisory_lock(%s, %s)", LOCK_KEY)]
    assert conn.closed


@pytest.mark.parametrize("row", [(False,), None])
def test_contention_never_enters_work(row):
    conn = FakeConnection(row)
    with pytest.raises(SourceBusy):
        with source_access(connect=lambda: conn):
            pytest.fail("work must not run")
    assert conn.closed


def test_work_error_closes_session():
    conn = FakeConnection()
    with pytest.raises(ValueError, match="work failed"):
        with source_access(connect=lambda: conn):
            raise ValueError("work failed")
    assert conn.closed


def test_query_error_closes_session():
    conn = FakeConnection(failure=OSError("database unavailable"))
    with pytest.raises(OSError):
        with source_access(connect=lambda: conn):
            pytest.fail("work must not run")
    assert conn.closed


def test_connect_failure_never_enters_work():
    def fail():
        raise OSError("database unavailable")
    with pytest.raises(OSError):
        with source_access(connect=fail):
            pytest.fail("work must not run")
