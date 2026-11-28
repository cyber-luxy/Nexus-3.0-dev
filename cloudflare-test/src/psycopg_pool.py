"""Substituto do psycopg_pool: sem pool real, cada connection() e um cliente HTTP leve."""
import contextlib

from neon_http import NeonConnection


class ConnectionPool:
    def __init__(self, conninfo="", check=None, min_size=0, max_size=5, timeout=20,
                 max_idle=60, max_lifetime=1800, kwargs=None, open=False, **_ignored):
        self._conninfo = conninfo
        self._row_factory = (kwargs or {}).get("row_factory")
        self._timeout = timeout
        self.closed = True
        if open:
            self.open()

    @staticmethod
    def check_connection(conn):
        return None

    def open(self, wait=False, timeout=30.0):
        self.closed = False

    def wait(self, *a, **k):
        return None

    def close(self, *a, **k):
        self.closed = True

    def get_stats(self):
        return {}

    @contextlib.contextmanager
    def connection(self, timeout=None):
        conn = NeonConnection(self._conninfo, self._row_factory, timeout or self._timeout)
        try:
            yield conn
        finally:
            conn.close()