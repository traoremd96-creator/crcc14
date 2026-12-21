import os
import psycopg2
import psycopg2.extras

DATABASE_URL = os.environ.get("DATABASE_URL")

class CursorWrapper:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql, params=None):
        if params is not None:
            sql = sql.replace("?", "%s")
            return self._cur.execute(sql, params)
        sql = sql.replace("?", "%s")
        return self._cur.execute(sql)

    def executemany(self, sql, seq):
        sql = sql.replace("?", "%s")
        return self._cur.executemany(sql, seq)

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=None):
        return self._cur.fetchmany(size)

    def close(self):
        return self._cur.close()

    @property
    def lastrowid(self):
        return None

    @property
    def rowcount(self):
        return self._cur.rowcount

class ConnWrapper:
    def __init__(self, conn):
        self._conn = conn
        self.row_factory = None

    def cursor(self):
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        return CursorWrapper(cur)

    def execute(self, sql, params=None):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def executemany(self, sql, seq):
        cur = self.cursor()
        cur.executemany(sql, seq)
        return cur

    def commit(self):
        return self._conn.commit()

    def rollback(self):
        return self._conn.rollback()

    def close(self):
        return self._conn.close()

def connect(path=None):
    conn = psycopg2.connect(DATABASE_URL)
    return ConnWrapper(conn)

Row = dict
