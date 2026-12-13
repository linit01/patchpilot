import logging

logger = logging.getLogger(__name__)
import asyncpg
import os
from typing import Optional, List, Dict

class DatabaseClient:
    def __init__(self):
        # Store connection params individually — never build a URL string with the
        # password embedded in it. Passwords containing URL special chars (@, :, /)
        # silently corrupt the parsed host/port and cause cryptic connection errors.
        self._db_host     = os.getenv('POSTGRES_HOST', 'localhost')
        self._db_port     = int(os.getenv('POSTGRES_PORT', '5432'))
        self._db_user     = os.getenv('POSTGRES_USER', 'patchpilot')
        self._db_password = os.getenv('POSTGRES_PASSWORD', 'patchpilot')
        self._db_name     = os.getenv('POSTGRES_DB', 'patchpilot')
        self.pool = None

    async def connect(self):
        """Create database connection pool"""
        if not self.pool:
            self.pool = await asyncpg.create_pool(
                host=self._db_host,
                port=self._db_port,
                user=self._db_user,
                password=self._db_password,
                database=self._db_name,
            )
    
    async def close(self):
        """Close database connection pool"""
        if self.pool:
            await self.pool.close()
            print("DatabaseClient connection closed")

    async def execute(self, query: str, *args):
        """Execute a query"""
        async with self.pool.acquire() as conn:
            return await conn.execute(query, *args)
    
    async def fetch(self, query: str, *args):
        """Fetch multiple rows"""
        async with self.pool.acquire() as conn:
            return await conn.fetch(query, *args)
    
    async def fetchrow(self, query: str, *args):
        """Fetch a single row"""
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def get_all_hosts(self) -> List[Dict]:
        """Get all hosts from database"""
        query = "SELECT * FROM hosts ORDER BY hostname"
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query)
            return [dict(row) for row in rows]
    
    async def get_host_by_hostname(self, hostname: str) -> Optional[Dict]:
        """Get a specific host by hostname"""
        query = "SELECT * FROM hosts WHERE hostname = $1"
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, hostname)
            return dict(row) if row else None

    async def upsert_host(self, hostname: str, ip_address: str, os_type: str,
                         os_family: str, status: str, total_updates: int,
                         reboot_required: bool = False,
                         check_fail_reason: str = None) -> Optional[Dict]:
        """Insert or update a host.

        check_fail_reason carries why a check marked the host unreachable
        (SSH failure vs. fact gathering failure).  Pass None on a healthy
        check: that clears both the reason and check_fail_at, so a recovered
        host stops alerting.  check_fail_at holds the FIRST failure in a run
        of consecutive failures, so the alert can say how long it has been
        failing rather than resetting every check cycle.
        """
        query = """
            INSERT INTO hosts (hostname, ip_address, os_type, os_family, status, total_updates, reboot_required, last_checked,
                               check_fail_reason, check_fail_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, NOW(),
                    $8, CASE WHEN $8::text IS NULL THEN NULL ELSE NOW() END)
            ON CONFLICT (hostname)
            DO UPDATE SET
                ip_address = CASE WHEN EXCLUDED.ip_address != '' THEN EXCLUDED.ip_address ELSE hosts.ip_address END,
                os_type = CASE WHEN EXCLUDED.os_type != '' THEN EXCLUDED.os_type ELSE hosts.os_type END,
                os_family = CASE WHEN EXCLUDED.os_family != '' THEN EXCLUDED.os_family ELSE hosts.os_family END,
                status = EXCLUDED.status,
                total_updates = EXCLUDED.total_updates,
                reboot_required = EXCLUDED.reboot_required,
                last_checked = NOW(),
                check_fail_reason = EXCLUDED.check_fail_reason,
                check_fail_at = CASE
                    WHEN EXCLUDED.check_fail_reason IS NULL THEN NULL
                    ELSE COALESCE(hosts.check_fail_at, NOW())
                END
            RETURNING *
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, hostname, ip_address, os_type, os_family, status, total_updates,
                                      reboot_required, check_fail_reason)
            return dict(row) if row else None

    async def record_check_incomplete(self, hostname: str, reason: str) -> bool:
        """Record that a check never reported on this host, without asserting a status.

        A host missing from Ansible's output was NOT observed to be down: the
        play may have aborted early or the whole run may have hit run_check's
        hard timeout.  Writing status='unreachable' here claims knowledge we
        do not have, and it used to also zero total_updates and delete the
        host's package rows -- so one slow check emptied a healthy host's
        update list and, inside a patch window, made it look "resolved".

        So this touches only the failure reason.  status, total_updates,
        reboot_required, packages and last_checked are all left alone;
        last_checked in particular must stay stale so the staleness
        auto-trigger still fires.  check_fail_at keeps the first failure of a
        consecutive run.  A completed check clears both columns via
        upsert_host(check_fail_reason=None).
        """
        query = """
            UPDATE hosts
            SET check_fail_reason = $2,
                check_fail_at = COALESCE(check_fail_at, NOW())
            WHERE hostname = $1
        """
        async with self.pool.acquire() as conn:
            # asyncpg returns a status string like "UPDATE 1"
            result = await conn.execute(query, hostname, reason)
            try:
                return int(result.split()[-1]) > 0
            except (ValueError, IndexError):
                return False

    async def hold_status_within_grace(self, hostname: str, reason: str,
                                       grace_seconds: int) -> bool:
        """Record an unreachable result without changing the host's status, if
        the host is still inside its grace period.  Returns True if it was held.

        Held only when the host has a real status from an earlier completed
        check (not unknown, never checked, or already unreachable) and its
        first consecutive failure, check_fail_at, is either unset or more
        recent than grace_seconds ago.  Like record_check_incomplete, this
        touches only check_fail_reason and check_fail_at, so status, packages
        and last_checked stay as the last completed check left them.  One
        statement, so the decision and the write cannot disagree.
        """
        query = """
            UPDATE hosts
            SET check_fail_reason = $2,
                check_fail_at = COALESCE(check_fail_at, NOW())
            WHERE hostname = $1
              AND status IS NOT NULL
              AND status NOT IN ('unreachable', 'unknown')
              AND last_checked IS NOT NULL
              AND (check_fail_at IS NULL
                   OR check_fail_at > NOW() - make_interval(secs => $3::double precision))
            RETURNING id
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, hostname, reason, float(grace_seconds))
            return row is not None

    async def get_packages_for_host(self, host_id: str) -> List[Dict]:
        """Get all packages for a specific host"""
        query = "SELECT * FROM packages WHERE host_id = $1 ORDER BY package_name"
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, host_id)
            return [dict(row) for row in rows]

    async def delete_packages_for_host(self, host_id: str):
        """Delete all packages for a host"""
        query = "DELETE FROM packages WHERE host_id = $1"
        async with self.pool.acquire() as conn:
            await conn.execute(query, host_id)

    async def upsert_package(self, host_id: str, package_name: str,
                            current_version: str, available_version: str,
                            update_type: str = "apt",
                            package_id: str = None) -> Optional[Dict]:
        """Insert or update a package. package_id stores MAS numeric ID or winget Package.Id."""
        query = """
            INSERT INTO packages (host_id, package_name, current_version, available_version, update_type, package_id)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (host_id, package_name)
            DO UPDATE SET
                current_version = EXCLUDED.current_version,
                available_version = EXCLUDED.available_version,
                update_type = EXCLUDED.update_type,
                package_id = EXCLUDED.package_id
            RETURNING *
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, host_id, package_name, current_version, available_version, update_type, package_id)
            return dict(row) if row else None

    async def insert_package(self, host_id: str, package_name: str,
                            current_version: str, available_version: str):
        """Insert a package (legacy method for compatibility)"""
        return await self.upsert_package(host_id, package_name, current_version, available_version)

    async def get_duplicate_apps_for_host(self, host_id: str) -> List[Dict]:
        """Get all duplicate-app records for a specific host (macOS)."""
        query = "SELECT * FROM duplicate_apps WHERE host_id = $1 ORDER BY app_name"
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, host_id)
            return [dict(row) for row in rows]

    async def delete_duplicate_apps_for_host(self, host_id: str):
        """Delete all duplicate-app records for a host (cleared each scan)."""
        query = "DELETE FROM duplicate_apps WHERE host_id = $1"
        async with self.pool.acquire() as conn:
            await conn.execute(query, host_id)

    async def upsert_duplicate_app(self, host_id: str, bundle_id: str,
                                   app_name: str, paths: List[str]) -> Optional[Dict]:
        """Insert or update a duplicate-app record (one row per host+bundle_id)."""
        query = """
            INSERT INTO duplicate_apps (host_id, bundle_id, app_name, paths)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (host_id, bundle_id)
            DO UPDATE SET
                app_name = EXCLUDED.app_name,
                paths = EXCLUDED.paths,
                detected_at = NOW()
            RETURNING *
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, host_id, bundle_id, app_name, paths)
            return dict(row) if row else None

    async def record_patch_execution(self, host_id: str, status: str, 
                                    packages_updated: int, execution_time: float,
                                    output: str = "") -> Optional[Dict]:
        """Record a patch execution in history"""
        query = """
            INSERT INTO patch_history (host_id, status, packages_updated, execution_time, output)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, host_id, status, packages_updated, execution_time, output)
            return dict(row) if row else None

    async def get_patch_history(self, host_id: Optional[str] = None, limit: int = 50) -> List[Dict]:
        """Get patch history, optionally filtered by host"""
        if host_id:
            query = "SELECT * FROM patch_history WHERE host_id = $1 ORDER BY execution_time DESC LIMIT $2"
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(query, host_id, limit)
                return [dict(row) for row in rows]
        else:
            query = "SELECT * FROM patch_history ORDER BY execution_time DESC LIMIT $1"
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(query, limit)
                return [dict(row) for row in rows]

    async def get_stats(self):
        """Get summary statistics"""
        query = """
            SELECT
                COUNT(*) as total_hosts,
                COUNT(*) FILTER (WHERE status = 'up-to-date') as up_to_date,
                COUNT(*) FILTER (WHERE status = 'updates-available') as need_updates,
                COUNT(*) FILTER (WHERE status = 'unreachable') as unreachable,
                COALESCE(SUM(total_updates), 0) as total_pending_updates
            FROM hosts
        """
        async with self.pool.acquire() as conn:
            result = await conn.fetchrow(query)
            return {
                "total_hosts": result['total_hosts'],
                "up_to_date": result['up_to_date'],
                "need_updates": result['need_updates'],
                "unreachable": result['unreachable'],
                "total_pending_updates": result['total_pending_updates']
            }
