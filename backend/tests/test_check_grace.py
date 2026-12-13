"""Tests for backend/check_grace.py — the unreachable grace period.

The database side (Database.hold_status_within_grace) is a single SQL
statement and is not exercised here; these tests cover which results are
offered to it and what reason is recorded.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_grace as cg  # noqa: E402


class FakeDB:
    def __init__(self, in_grace=True):
        self.in_grace = in_grace
        self.calls = []

    async def hold_status_within_grace(self, hostname, reason, grace_seconds):
        self.calls.append((hostname, reason, grace_seconds))
        return self.in_grace


def run(coro):
    return asyncio.run(coro)


def test_parse_grace_seconds():
    assert cg.parse_grace_seconds(None) == 600
    assert cg.parse_grace_seconds("") == 600
    assert cg.parse_grace_seconds("  ") == 600
    assert cg.parse_grace_seconds("abc") == 600
    assert cg.parse_grace_seconds("300") == 300
    assert cg.parse_grace_seconds(" 0 ") == 0
    assert cg.parse_grace_seconds("-5") == 0


def test_describe_grace():
    assert cg.describe_grace(600) == "10 minutes"
    assert cg.describe_grace(60) == "1 minute"
    assert cg.describe_grace(90) == "90 seconds"


def test_unreachable_within_grace_is_held():
    db = FakeDB(in_grace=True)
    data = {"status": "unreachable", "status_reason": "SSH unreachable: No route to host"}
    assert run(cg.hold_within_grace(db, "host01.example.lan", data, 600)) is True
    hostname, reason, grace = db.calls[0]
    assert hostname == "host01.example.lan" and grace == 600
    assert "No route to host" in reason and "10 minutes" in reason


def test_unreachable_past_grace_is_written():
    db = FakeDB(in_grace=False)
    data = {"status": "unreachable", "status_reason": "SSH unreachable"}
    assert run(cg.hold_within_grace(db, "host01.example.lan", data, 600)) is False
    assert len(db.calls) == 1


def test_missing_reason_still_recorded():
    db = FakeDB()
    run(cg.hold_within_grace(db, "h", {"status": "unreachable"}, 600))
    assert "no reason captured" in db.calls[0][1]


def test_other_statuses_never_held():
    db = FakeDB()
    for status in ("up-to-date", "updates-available", "failed", "unknown"):
        assert run(cg.hold_within_grace(db, "h", {"status": status}, 600)) is False
    assert db.calls == []


def test_zero_grace_disables():
    db = FakeDB()
    assert run(cg.hold_within_grace(db, "h", {"status": "unreachable"}, 0)) is False
    assert db.calls == []


def test_reason_keeps_failure_hint_keywords():
    # _check_failure_hint in app.py matches substrings of the stored reason;
    # the grace wording must not hide the original reason from it.
    r = cg.grace_reason("Fact gathering failed: You have not agreed to the Xcode license", 600)
    assert "xcode" in r.lower() and "licen" in r.lower()
