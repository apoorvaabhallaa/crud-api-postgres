import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ["DATABASE_URL"]
PORT = int(os.environ.get("PORT", 8000))


def run_query(sql, params=(), fetch=None):
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(sql, params)
    result = None
    if fetch == "one":
        result = cur.fetchone()
    elif fetch == "all":
        result = cur.fetchall()
    conn.commit()
    conn.close()
    return result


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

run_query("""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        name TEXT,
        address TEXT,
        phone TEXT,
        password TEXT
    )
""")

COLUMNS = "id, name, address, phone"  


class Handler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def get_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length))

    def get_id(self):
        parts = self.path.strip("/").split("/")
        return int(parts[1]) if len(parts) == 2 else None

    
    def do_GET(self):
        user_id = self.get_id()
        if user_id is None:
            users = run_query(f"SELECT {COLUMNS} FROM users", fetch="all")
            self.send_json(200, users)
        else:
            user = run_query(f"SELECT {COLUMNS} FROM users WHERE id=%s", (user_id,), "one")
            self.send_json(200 if user else 404, user or {"error": "Not found"})

    
    def do_POST(self):
        d = self.get_body()
        user = run_query(
            f"INSERT INTO users (name, address, phone, password) "
            f"VALUES (%s, %s, %s, %s) RETURNING {COLUMNS}",
            (d["name"], d["address"], d["phone"], hash_password(d["password"])),
            "one",
        )
        self.send_json(201, user)

    
    def do_PUT(self):
        user_id = self.get_id()
        d = self.get_body()
        user = run_query(
            f"UPDATE users SET name=%s, address=%s, phone=%s WHERE id=%s RETURNING {COLUMNS}",
            (d["name"], d["address"], d["phone"], user_id),
            "one",
        )
        self.send_json(200 if user else 404, user or {"error": "Not found"})

    
    def do_DELETE(self):
        user_id = self.get_id()
        run_query("DELETE FROM users WHERE id=%s", (user_id,))
        self.send_json(200, {"message": "Deleted"})


print(f"Server running on port {PORT}")
HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
