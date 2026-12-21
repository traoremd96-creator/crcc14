import os
DATABASE_URL = os.environ.get("DATABASE_URL")

if DATABASE_URL:
    import psycopg2

    class CursorWrapper:
        def __init__(self, cur):
            self.cur = cur
        def execute(self, sql, params=()):
            sql = sql.replace("INTEGER PRIMARY KEY", "SERIAL PRIMARY KEY")
            sql = sql.replace("AUTOINCREMENT", "")
            sql = sql.replace("?", "%s")
            self.cur.execute(sql, params)
            return self
        def fetchall(self):
            return self.cur.fetchall()
        def fetchone(self):
            return self.cur.fetchone()

    class ConnWrapper:
        def __init__(self, conn):
             self.conn = conn
             self._conn = conn
            def cursor(self):
                   return CursorWrapper(self._conn.cursor())
        def execute(self, sql, params=()):
            cur = self.conn.cursor()
            w = CursorWrapper(cur)
            w.execute(sql, params)
            return w
        def commit(self):
            self.conn.commit()
        def close(self):
            self.conn.close()

    def connect(path=None):
        conn = psycopg2.connect(DATABASE_URL)
        return ConnWrapper(conn)

else:
    import sqlite3 as _sqlite3
    def connect(path=None):
        return _sqlite3.connect("employes.db")
