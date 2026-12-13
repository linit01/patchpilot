"""Grace period before a host that stops answering is shown as unreachable.

A laptop that sleeps after a minute idle drops off Wi-Fi between checks, and
the next check fails with "No route to host".  That is a real result, but
flipping the dashboard to a red Unreachable for a short nap is a false alarm:
the next check a few minutes later finds the host again.

So an "unreachable" result only replaces a host's status once the host has
been failing for at least ``unreachable_grace_seconds``.  Until then the last
good status, update count and package list stay as they are, and the reason
is recorded so the alerts panel shows a warning ("last check did not
complete") instead of an error.

The clock is ``hosts.check_fail_at``: the first failure in a run of
consecutive failed or incomplete checks, cleared by the next completed check.
This module holds only the decision; the database update is
``Database.hold_status_within_grace``, which applies it in one statement.
"""

from typing import Optional

DEFAULT_GRACE_SECONDS = 600


def parse_grace_seconds(raw: Optional[str], default: int = DEFAULT_GRACE_SECONDS) -> int:
    """Read the setting value.  0 turns the grace period off; bad values use the default."""
    if raw is None or not str(raw).strip():
        return default
    try:
        return max(0, int(str(raw).strip()))
    except ValueError:
        return default


def describe_grace(seconds: int) -> str:
    if seconds % 60 == 0:
        minutes = seconds // 60
        return f"{minutes} minute" + ("" if minutes == 1 else "s")
    return f"{seconds} seconds"


def grace_reason(reason: Optional[str], grace_seconds: int) -> str:
    """The check_fail_reason stored while a host's status is held."""
    return (
        f"Host did not respond; its last known status is kept until it has been "
        f"failing for {describe_grace(grace_seconds)}: "
        f"{reason or 'no reason captured by the playbook'}"
    )


async def hold_within_grace(db, hostname: str, data: dict, grace_seconds: int) -> bool:
    """Return True if this check result was held back instead of written.

    Only an ``unreachable`` result is ever held.  The database side decides
    whether the host is still inside its grace period (see
    ``Database.hold_status_within_grace``); a host that is new, never checked,
    or already unreachable is written straight away.
    """
    if grace_seconds <= 0 or data.get("status") != "unreachable":
        return False
    return await db.hold_status_within_grace(
        hostname,
        grace_reason(data.get("status_reason"), grace_seconds),
        grace_seconds,
    )
