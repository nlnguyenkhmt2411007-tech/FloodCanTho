"""FloodCanTho PostgreSQL adapter candidate (not wired to production).
Only for reviewed service SQL. Serialize managed sessions conservatively to
preserve SQLite BEGIN IMMEDIATE invariants until finer locking is reviewed.
Do not use a direct owner credential for the eventual runtime role.
"""
import re
from contextlib import contextmanager

ID_TABLES = {'users','flood_reports','report_images','report_verifications','flood_videos','audit_logs','auth_identities','auth_tokens','user_sessions','google_auth_challenges','community_comments'}


def check(condition, label):
    if not condition:
        raise RuntimeError(label)


def translate(query, params):
    # Only for reviewed service SQL. Not a general SQLite SQL translator.
    q = query.strip().rstrip(';')
    if q.upper() in {'BEGIN', 'BEGIN IMMEDIATE'}:
        return None, False
    if re.search(r'\b(PRAGMA|ATTACH|DETACH|CREATE|ALTER|DROP|COMMIT|ROLLBACK)\b', q, re.I):
        raise RuntimeError('Unexpected SQL in service probe')
    q = re.sub(r"strftime\('%Y-%m-%dT%H:%M:%SZ'\s*,\s*'now'\s*,\s*'-1 minute'\)",
               "to_char((clock_timestamp() - interval '1 minute') AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')", q)
    q = re.sub(r"strftime\('%Y-%m-%dT%H:%M:%SZ'\s*,\s*'now'\)",
               "to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')", q)
    q = re.sub(r'\bWHERE\s+email\s*=\s*\?', 'WHERE lower(email) = lower(?)', q, flags=re.I)
    # SQLite default LIKE is ASCII case-insensitive; ILIKE approximate for probe.
    q = re.sub(r'\bLIKE\s+\?', 'ILIKE ?', q, flags=re.I)
    if re.match(r'INSERT\s+OR\s+IGNORE\s+INTO\s+community_reactions\b', q, re.I):
        q = re.sub(r'^INSERT\s+OR\s+IGNORE', 'INSERT', q, flags=re.I) + ' ON CONFLICT (report_id, user_id) DO NOTHING'
    if re.search(r'\bstrftime\s*\(|\bINSERT\s+OR\b', q, re.I):
        raise RuntimeError('Untranslated SQLite SQL')
    ins = re.match(r'INSERT\s+INTO\s+([a-z_]+)\b', q, re.I)
    returning = bool(ins and ins.group(1).lower() in ID_TABLES and not re.search(r'\bRETURNING\b', q, re.I))
    if returning:
        q += ' RETURNING id'
    if q.count('?') != len(params):
        raise RuntimeError('Placeholder count mismatch in reviewed SQL')
    if params:
        q = q.replace('%', '%%').replace('?', '%s')
    return q, returning


class Row(dict):
    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        return self._values[key] if isinstance(key, (int, slice)) else super().__getitem__(key)


class Result:
    def __init__(self, cursor=None, returning=False):
        self.cursor = cursor
        self.rowcount = cursor.rowcount if cursor is not None else -1
        self.lastrowid = None
        if returning:
            r = cursor.fetchone()
            self.lastrowid = r[0] if r is not None else None

    def fetchone(self):
        r = self.cursor.fetchone()
        return None if r is None else Row([d.name for d in self.cursor.description], r)

    def fetchall(self):
        names = [d.name for d in self.cursor.description]
        return [Row(names, r) for r in self.cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class RuntimeAdapter:
    def __init__(self, conn):
        self.conn = conn

    @property
    def in_transaction(self):
        # libpq TransactionStatus.INTRANS == 2. INERROR is deliberately false:
        # an aborted transaction must not authorize writes. Read the live state.
        return int(self.conn.info.transaction_status) == 2

    def execute(self, query, params=()):
        if not self.in_transaction:
            raise RuntimeError('SQL requires an active managed transaction')
        q, returning = translate(query, params)
        if q is None:
            if not self.in_transaction:
                raise RuntimeError('BEGIN requires an active managed transaction')
            return Result()
        c = self.conn.execute(q, params) if params else self.conn.execute(q)
        return Result(c, returning)


# Stable, app-specific transaction advisory lock. Every managed session,
# including reads, must take it before touching application tables.
LOCK_KEY = (172803514, 220241)

@contextmanager
def transaction_on(conn, schema=None):
    from psycopg import sql
    with conn.transaction():
        conn.execute("SET LOCAL lock_timeout = '5s'")
        conn.execute("SET LOCAL statement_timeout = '30s'")
        conn.execute('SELECT pg_advisory_xact_lock(%s, %s)', LOCK_KEY)
        if schema is not None:
            if not re.fullmatch(r'[a-z_][a-z0-9_]{0,62}', schema):
                raise RuntimeError('Invalid application schema')
            conn.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
        yield RuntimeAdapter(conn)

@contextmanager
def database_session(connect_options, schema='fct_app'):
    import psycopg
    opts = dict(connect_options)
    if not opts.get('sslrootcert'):
        raise RuntimeError('Explicit CA path required')
    opts.update(sslmode='verify-full', connect_timeout=15, prepare_threshold=None)
    with psycopg.connect(**opts) as conn:
        with transaction_on(conn, schema) as adapter:
            yield adapter
