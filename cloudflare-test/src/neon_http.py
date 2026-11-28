"""Driver minimo estilo psycopg sobre o endpoint HTTP SQL do Neon.

Limitacao: cada execute() e autocommit (HTTP nao tem transacao interativa).
"""
import json
import re
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import urlsplit

from _syncfetch import sync_fetch, FetchError
from psycopg import errors as E
from psycopg.rows import dict_row

_INT = {20, 21, 23, 26}
_FLOAT = {700, 701}


def _array_literal(seq):
    parts = []
    for x in seq:
        if x is None:
            parts.append("NULL")
        else:
            s = str(x).replace("\\", "\\\\").replace('"', '\\"')
            parts.append('"' + s + '"')
    return "{" + ",".join(parts) + "}"


def _adapt(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float, Decimal)):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, dict):
        return json.dumps(v)
    if isinstance(v, (list, tuple, set)):
        return _array_literal(list(v))
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "\\x" + bytes(v).hex()
    return str(v)


def _convert(sql, params):
    """%s -> $1.. ; %% -> %. Sem params, o SQL segue intacto (igual ao psycopg)."""
    if params is None:
        return sql, []
    params = list(params)
    out, i, n = [], 0, 0
    while i < len(sql):
        c = sql[i]
        if c == "%" and sql[i + 1:i + 2] == "s":
            n += 1
            out.append("$%d" % n)
            i += 2
            continue
        if c == "%" and sql[i + 1:i + 2] == "%":
            out.append("%")
            i += 2
            continue
        out.append(c)
        i += 1
    if n != len(params):
        raise E.ProgrammingError("placeholders (%d) != parametros (%d)" % (n, len(params)))
    return "".join(out), [_adapt(p) for p in params]


def _parse_ts(s):
    s = s.replace(" ", "T", 1)
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return s


def _coerce(v, oid):
    if v is None:
        return None
    try:
        if oid == 16:
            return v in ("t", "true", True)
        if oid in _INT:
            return int(v)
        if oid in _FLOAT:
            return float(v)
        if oid == 1700:
            return Decimal(v)
        if oid in (1114, 1184):
            return _parse_ts(v)
        if oid == 1082:
            return date.fromisoformat(v)
        if oid in (114, 3802):
            return json.loads(v) if isinstance(v, str) else v
        if oid == 17:
            return bytes.fromhex(v[2:])
    except (ValueError, TypeError):
        return v
    return v


def _raise_for(data, status):
    code = (data or {}).get("code") or ""
    msg = (data or {}).get("message") or ("HTTP %s" % status)
    cls = {
        "23505": E.UniqueViolation, "23503": E.ForeignKeyViolation,
        "23502": E.NotNullViolation, "23514": E.CheckViolation,
    }.get(code)
    if cls is None:
        if code.startswith("23"):
            cls = E.IntegrityError
        elif code.startswith("42"):
            cls = E.ProgrammingError
        else:
            cls = E.OperationalError
    raise cls(msg)


class NeonCursor:
    def __init__(self, conn):
        self._conn = conn
        self._rows = []
        self._pos = 0
        self.rowcount = -1
        self.description = None

    def execute(self, query, params=None):
        self._rows, self.rowcount, self.description = self._conn._run(query, params)
        self._pos = 0
        return self

    def executemany(self, query, seq):
        for p in seq:
            self.execute(query, p)

    def fetchone(self):
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchmany(self, size=1):
        rows = self._rows[self._pos:self._pos + size]
        self._pos += len(rows)
        return rows

    def fetchall(self):
        rows = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rows

    def __iter__(self):
        while (r := self.fetchone()) is not None:
            yield r

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class NeonConnection:
    def __init__(self, conninfo, row_factory=None, timeout=20):
        parts = urlsplit(conninfo)
        if not parts.hostname:
            raise E.OperationalError("DATABASE_URL invalida")
        self._conninfo = conninfo
        self._url = "https://%s/sql" % parts.hostname
        self._dict = row_factory is dict_row
        self._timeout = timeout
        self.autocommit = True
        self.closed = False

    def _run(self, sql, params):
        sql2, args = _convert(sql, params)
        body = json.dumps({"query": sql2, "params": args})
        headers = {
            "Content-Type": "application/json",
            "Neon-Connection-String": self._conninfo,
            "Neon-Raw-Text-Output": "true",
            "Neon-Array-Mode": "true",
        }
        last = None
        for _ in range(2):  # 1 retry para falha de rede / compute acordando
            try:
                status, _h, raw = sync_fetch("POST", self._url, headers, body, self._timeout)
            except FetchError as exc:
                last = exc
                continue
            try:
                data = json.loads(raw.decode("utf-8"))
            except ValueError:
                data = {"message": raw[:200].decode("utf-8", "replace")}
            if status >= 500 and sql2.lstrip().upper().startswith("SELECT"):
                last = E.OperationalError(data.get("message", "HTTP %s" % status))
                continue
            if status != 200:
                _raise_for(data, status)
            fields = data.get("fields") or []
            names = [f["name"] for f in fields]
            oids = [f.get("dataTypeID") for f in fields]
            rows = []
            for r in data.get("rows") or []:
                vals = tuple(_coerce(v, o) for v, o in zip(r, oids))
                rows.append(dict(zip(names, vals)) if self._dict else vals)
            desc = [(n,) for n in names] or None
            return rows, data.get("rowCount", len(rows)), desc
        raise E.OperationalError("Falha ao falar com o Neon: %s" % last)

    def execute(self, query, params=None):
        return NeonCursor(self).execute(query, params)

    def cursor(self, *a, **k):
        return NeonCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False