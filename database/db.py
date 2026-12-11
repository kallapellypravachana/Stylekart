"""MySQL database connection and parameterized query helpers using PyMySQL."""

from contextlib import contextmanager
import ssl
import pymysql
from pymysql.cursors import DictCursor
from flask import current_app, g


def create_connection(config=None):
    """Create a new PyMySQL connection using application configuration."""
    cfg = config or current_app.config
    factory = cfg.get("DB_CONNECTION_FACTORY")
    if callable(factory):
        return factory(cfg)

    return pymysql.connect(
        host=cfg["MYSQL_HOST"],
        port=int(cfg["MYSQL_PORT"]),
        user=cfg["MYSQL_USER"],
        password=cfg["MYSQL_PASSWORD"],
        database=cfg["MYSQL_DB"],
        charset=cfg.get("MYSQL_CHARSET", "utf8mb4"),
        cursorclass=DictCursor,
        autocommit=False,
        ssl=ssl.create_default_context(),
    )


def get_db():
    """Return the per-request MySQL connection, creating it if needed."""
    if "db_conn" not in g:
        g.db_conn = create_connection()
    return g.db_conn


def close_db(_exception=None):
    """Close the per-request MySQL connection at teardown."""
    conn = g.pop("db_conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def init_app(app):
    """Register database teardown hooks with the Flask app."""
    app.teardown_appcontext(close_db)


def query_all(sql, params=None):
    """Execute a parameterized SELECT query and return all rows as dicts."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchall()


def query_one(sql, params=None):
    """Execute a parameterized SELECT query and return a single row or None."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchone()


def execute_query(sql, params=None, commit=True):
    """Execute an INSERT, UPDATE, or DELETE statement safely."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params or ())
        last_id = cursor.lastrowid
        rowcount = cursor.rowcount
    if commit:
        conn.commit()
    return {"lastrowid": last_id, "rowcount": rowcount}


@contextmanager
def transaction():
    """Context manager for atomic multi-statement MySQL transactions."""
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
