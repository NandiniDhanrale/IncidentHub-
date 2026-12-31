"""Portable transactional event store. PostgreSQL for cloud; SQLite for local demos."""
import os, sqlite3, json, hashlib, secrets, time
from contextlib import contextmanager

def now(): return time.time()
def token(): return secrets.token_urlsafe(32)
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def enc(value): return json.dumps(value, separators=(",", ":"), allow_nan=False)
def dec(value): return json.loads(value) if isinstance(value,(str,bytes,bytearray)) else value
DATABASE_URL = os.getenv("DATABASE_URL", "")
PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
if PG:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb

@contextmanager
def connection():
    if PG:
        c = psycopg.connect(DATABASE_URL.replace("postgres://", "postgresql://", 1), row_factory=dict_row, client_encoding="UTF8")
    else:
        c = sqlite3.connect(os.getenv("SQLITE_PATH", "incidenthub.db"), timeout=15)
        c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()

def json_value(value): return Jsonb(value) if PG else enc(value)

def q(c, sql, args=()):
    return c.execute(sql.replace("?", "%s") if PG else sql, args)

def init():
    with connection() as c:
        for sql in [
            "CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, state TEXT NOT NULL, seq INTEGER NOT NULL)",
            "CREATE TABLE IF NOT EXISTS events (incident TEXT NOT NULL REFERENCES incidents(id), seq INTEGER NOT NULL, at DOUBLE PRECISION NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(incident,seq))",
            "CREATE TABLE IF NOT EXISTS sessions (hash TEXT PRIMARY KEY, incident TEXT NOT NULL REFERENCES incidents(id), participant TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS invites (hash TEXT PRIMARY KEY, incident TEXT NOT NULL REFERENCES incidents(id), revoked INTEGER NOT NULL DEFAULT 0)",
            "CREATE TABLE IF NOT EXISTS commands (incident TEXT NOT NULL REFERENCES incidents(id), actor TEXT NOT NULL, command_id TEXT NOT NULL, seq INTEGER NOT NULL, PRIMARY KEY(incident,actor,command_id))",
            "CREATE TABLE IF NOT EXISTS media (id TEXT PRIMARY KEY, incident TEXT NOT NULL REFERENCES incidents(id), mime TEXT NOT NULL, body TEXT NOT NULL, uploader TEXT NOT NULL)",
        ]: q(c, sql.replace("state TEXT", "state JSONB").replace("data TEXT", "data JSONB") if PG else sql)

def load(c, incident, lock=False):
    row = q(c, "SELECT * FROM incidents WHERE id=?" + (" FOR UPDATE" if lock and PG else ""), (incident,)).fetchone()
    return (dec(row["state"]), row["seq"]) if row else (None, 0)

def apply(state, patch):
    for key, val in patch.items():
        if key in ("participants","drones","annotations","messages","observations","requests"):
            state.setdefault(key, {}).update(val)
        else: state[key] = val
    return state

def append(c, incident, state, seq, kind, actor, patch, audience=None, details=None):
    seq += 1
    at = now()
    event = {"patch": patch, "audience": audience, "details": details or {}}
    state = apply(state, patch)
    q(c, "UPDATE incidents SET state=?,seq=? WHERE id=?", (json_value(state), seq, incident))
    q(c, "INSERT INTO events VALUES (?,?,?,?,?,?)", (incident, seq, at, kind, actor, json_value(event)))
    return seq

def events(c, incident, after=0, before=None):
    sql="SELECT * FROM events WHERE incident=? AND seq>?"
    args=[incident,after]
    if before is not None: sql+=" AND seq<=?"; args.append(before)
    return [{"seq":r["seq"],"at":r["at"],"kind":r["kind"],"actor":r["actor"],**dec(r["data"])}
            for r in q(c,sql+" ORDER BY seq",args).fetchall()]

def recent_events(c,incident,seq,limit=100):
    # Preserve the catch-up timeline without repeatedly transferring telemetry history.
    projection = "jsonb_build_object('audience',data->'audience','details',data->'details') AS data" if PG else "data"
    rows=q(c,"SELECT seq,at,kind,actor,"+projection+" FROM events WHERE incident=? AND seq<=? AND kind<>? ORDER BY seq DESC LIMIT ?",(incident,seq,"simulator.sample",limit)).fetchall()
    return [{"seq":r["seq"],"at":r["at"],"kind":r["kind"],"actor":r["actor"],"audience":dec(r["data"]).get("audience"),"details":dec(r["data"]).get("details",{})} for r in reversed(rows)]

def issue_session(c, incident, participant):
    t=token()
    q(c,"INSERT INTO sessions VALUES (?,?,?)",(digest(t),incident,participant))
    return t

def session(c, raw, incident):
    return q(c,"SELECT * FROM sessions WHERE hash=? AND incident=?",(digest(raw),incident)).fetchone() if raw else None
