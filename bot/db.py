"""SQLite storage. One lock serialises all access; every status change of an
order is a conditional UPDATE, so a payment or a delivery is applied once."""
from __future__ import annotations

import asyncio
import json
import secrets
import time

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    recipient    TEXT NOT NULL,
    stars        INTEGER NOT NULL CHECK (stars > 0),
    price_rub    INTEGER NOT NULL CHECK (price_rub > 0),
    method       TEXT NOT NULL,             -- sbp | crypto
    token        TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
        -- pending -> paid -> sending -> done
        -- retry (nothing paid, will try again) | review (needs a human) | expired | cancelled | refunded
    external_id  TEXT,                      -- Platega transaction / CryptoBot invoice id
    pay_url      TEXT,
    charge_id    TEXT,
    attempts     INTEGER NOT NULL DEFAULT 0,
    next_try     INTEGER NOT NULL DEFAULT 0,
    last_error   TEXT,
    tx           TEXT,                      -- TON transaction (message hash)
    intent       TEXT,                      -- signed transfer saved BEFORE sending (crash safety)
    created_at   INTEGER NOT NULL,
    expires_at   INTEGER NOT NULL,
    paid_at      INTEGER,
    done_at      INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS orders_ext ON orders(method, external_id) WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id, created_at);
"""


def now() -> int:
    return int(time.time())


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self.conn: aiosqlite.Connection | None = None
        self.lock = asyncio.Lock()

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(self.path, isolation_level=None)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.executescript(SCHEMA)

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None

    async def _exec(self, sql: str, args: tuple = ()):
        async with self.lock:
            return await self.conn.execute(sql, args)

    async def _all(self, sql: str, args: tuple = ()):
        async with self.lock:
            return list(await (await self.conn.execute(sql, args)).fetchall())

    async def _one(self, sql: str, args: tuple = ()):
        async with self.lock:
            return await (await self.conn.execute(sql, args)).fetchone()

    # ---- users / settings ------------------------------------------------------
    async def upsert_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        await self._exec(
            "INSERT INTO users (user_id, username, first_name, created_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET username = excluded.username, first_name = excluded.first_name",
            (user_id, username, first_name, now()))

    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = await self._one("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row else default

    async def set_setting(self, key: str, value: str) -> None:
        await self._exec("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                         (key, value))

    # ---- orders -----------------------------------------------------------------
    async def create_order(self, user_id: int, recipient: str, stars: int, price_rub: int, method: str,
                           ttl: int) -> int:
        """One open order per user: a new one cancels the previous unpaid order."""
        async with self.lock:
            await self.conn.execute("BEGIN IMMEDIATE")
            try:
                await self.conn.execute(
                    "UPDATE orders SET status = 'cancelled' WHERE user_id = ? AND status = 'pending'", (user_id,))
                cur = await self.conn.execute(
                    "INSERT INTO orders (user_id, recipient, stars, price_rub, method, token, created_at, expires_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (user_id, recipient, stars, price_rub, method, secrets.token_hex(8), now(), now() + ttl))
                await self.conn.execute("COMMIT")
                return cur.lastrowid
            except BaseException:
                await self.conn.execute("ROLLBACK")
                raise

    async def orders_last_hour(self, user_id: int) -> int:
        row = await self._one("SELECT COUNT(*) AS n FROM orders WHERE user_id = ? AND created_at > ?",
                              (user_id, now() - 3600))
        return row["n"]

    async def get_order(self, oid: int):
        return await self._one("SELECT * FROM orders WHERE id = ?", (oid,))

    async def set_payment(self, oid: int, external_id: str, url: str) -> None:
        await self._exec("UPDATE orders SET external_id = ?, pay_url = ? WHERE id = ?", (external_id, url, oid))

    async def cancel(self, oid: int, status: str = "cancelled") -> bool:
        cur = await self._exec("UPDATE orders SET status = ? WHERE id = ? AND status = 'pending'", (status, oid))
        return bool(cur.rowcount)

    async def mark_paid(self, oid: int, charge_id: str) -> bool:
        """pending/expired -> paid, exactly once (a late payment of an expired order is still honoured)."""
        cur = await self._exec(
            "UPDATE orders SET status = 'paid', charge_id = ?, paid_at = ? "
            "WHERE id = ? AND status IN ('pending', 'expired', 'cancelled')", (charge_id, now(), oid))
        return bool(cur.rowcount)

    async def claim_for_sending(self):
        """Take the next paid order for delivery (paid/retry -> sending), atomically."""
        async with self.lock:
            row = await (await self.conn.execute(
                "SELECT * FROM orders WHERE status IN ('paid', 'retry') AND next_try <= ? ORDER BY paid_at LIMIT 1",
                (now(),))).fetchone()
            if not row:
                return None
            cur = await self.conn.execute(
                "UPDATE orders SET status = 'sending', attempts = attempts + 1 WHERE id = ? AND status = ?",
                (row["id"], row["status"]))
            return row if cur.rowcount else None

    async def save_intent(self, oid: int, intent: dict) -> None:
        await self._exec("UPDATE orders SET intent = ? WHERE id = ? AND status = 'sending'",
                         (json.dumps(intent), oid))

    async def finish(self, oid: int, status: str, tx: str | None = None, error: str | None = None,
                     next_try: int = 0) -> bool:
        cur = await self._exec(
            "UPDATE orders SET status = ?, tx = COALESCE(?, tx), last_error = ?, next_try = ?, "
            "done_at = CASE WHEN ? = 'done' THEN ? ELSE done_at END WHERE id = ? AND status = 'sending'",
            (status, tx, error, next_try, status, now(), oid))
        return bool(cur.rowcount)

    async def recover_after_crash(self) -> list[int]:
        """Orders that were 'sending' when the process died: the transfer may have left
        the wallet, so they go to manual review instead of being sent again."""
        rows = await self._all("SELECT id FROM orders WHERE status = 'sending'")
        await self._exec("UPDATE orders SET status = 'review', last_error = 'process restarted during sending' "
                         "WHERE status = 'sending'")
        return [r["id"] for r in rows]

    async def admin_set(self, oid: int, status: str, allowed: tuple[str, ...]) -> bool:
        q = ",".join("?" * len(allowed))
        cur = await self._exec(f"UPDATE orders SET status = ?, next_try = 0 WHERE id = ? AND status IN ({q})",
                               (status, oid, *allowed))
        return bool(cur.rowcount)

    async def expire(self) -> list:
        rows = await self._all("SELECT * FROM orders WHERE status = 'pending' AND expires_at < ?", (now(),))
        out = []
        for r in rows:
            if await self.cancel(r["id"], "expired"):
                out.append(r)
        return out

    async def to_check(self, horizon: int = 6 * 3600):
        """Orders whose payment status we should poll (incl. recently expired: banks are slow)."""
        return await self._all("SELECT * FROM orders WHERE external_id IS NOT NULL AND status IN ('pending', 'expired') "
                               "AND created_at > ?", (now() - horizon,))

    async def user_orders(self, user_id: int, limit: int = 10):
        return await self._all("SELECT * FROM orders WHERE user_id = ? AND status NOT IN ('cancelled', 'expired') "
                               "ORDER BY id DESC LIMIT ?", (user_id, limit))

    async def by_status(self, statuses: tuple[str, ...], limit: int = 20):
        q = ",".join("?" * len(statuses))
        return await self._all(f"SELECT o.*, u.username FROM orders o LEFT JOIN users u ON u.user_id = o.user_id "
                               f"WHERE o.status IN ({q}) ORDER BY o.id DESC LIMIT ?", (*statuses, limit))

    async def stats(self) -> dict:
        day = now() - 86400
        q = "SELECT COUNT(*) AS n, COALESCE(SUM(stars), 0) AS stars, COALESCE(SUM(price_rub), 0) AS rub FROM orders " \
            "WHERE status = 'done'"
        total = await self._one(q)
        today = await self._one(q + " AND done_at > ?", (day,))
        review = await self._one("SELECT COUNT(*) AS n FROM orders WHERE status = 'review'")
        queue = await self._one("SELECT COUNT(*) AS n FROM orders WHERE status IN ('paid', 'retry', 'sending')")
        users = await self._one("SELECT COUNT(*) AS n FROM users")
        return {"total": total, "today": today, "review": review["n"], "queue": queue["n"], "users": users["n"]}
