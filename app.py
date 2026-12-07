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
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(sql, params)
        result = None
        if fetch == "one":
            result = cur.fetchone()
        elif fetch == "all":
            result = cur.fetchall()
        conn.commit()
        return result
    finally:
        conn.close()


def hash_password(password):
    return hashlib.sha256(str(password).encode()).hexdigest()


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
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def get_body(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(length))
        except (ValueError, json.JSONDecodeError):
            return None

    def get_id(self):
        parts = self.path.strip("/").split("/")
        if len(parts) == 2:
            try:
                return int(parts[1])
            except ValueError:
                return "invalid"
        return None

    def require_fields(self, d, fields):
        """Return a list of missing fields (empty list if all present)."""
        if not isinstance(d, dict):
            return fields
        return [f for f in fields if f not in d]

    def do_GET(self):
        try:
            user_id = self.get_id()
            if user_id == "invalid":
                self.send_json(400, {"error": "Invalid user id"})
            elif user_id is None:
                users = run_query(f"SELECT {COLUMNS} FROM users", fetch="all")
                self.send_json(200, users)
            else:
                user = run_query(
                    f"SELECT {COLUMNS} FROM users WHERE id=%s", (user_id,), "one"
                )
                self.send_json(200 if user else 404, user or {"error": "Not found"})
        except Exception as e:
            self.send_json(500, {"error": "Server error", "detail": str(e)})

    def do_POST(self):
        try:
            d = self.get_body()
            missing = self.require_fields(d, ["name", "address", "phone", "password"])
            if missing:
                self.send_json(
                    400, {"error": "Missing or invalid fields", "fields": missing}
                )
                return

            user = run_query(
                f"INSERT INTO users (name, address, phone, password) "
                f"VALUES (%s, %s, %s, %s) RETURNING {COLUMNS}",
                (d["name"], d["address"], d["phone"], hash_password(d["password"])),
                "one",
            )
            self.send_json(201, user)
        except Exception as e:
            self.send_json(500, {"error": "Server error", "detail": str(e)})

    def do_PUT(self):
        try:
            user_id = self.get_id()
            if user_id is None or user_id == "invalid":
                self.send_json(400, {"error": "A valid user id is required in the URL"})
                return

            d = self.get_body()
            missing = self.require_fields(d, ["name", "address", "phone"])
            if missing:
                self.send_json(
                    400, {"error": "Missing or invalid fields", "fields": missing}
                )
                return

            user = run_query(
                f"UPDATE users SET name=%s, address=%s, phone=%s "
                f"WHERE id=%s RETURNING {COLUMNS}",
                (d["name"], d["address"], d["phone"], user_id),
                "one",
            )
            self.send_json(200 if user else 404, user or {"error": "Not found"})
        except Exception as e:
            self.send_json(500, {"error": "Server error", "detail": str(e)})

    def do_DELETE(self):
        try:
            user_id = self.get_id()
            if user_id is None or user_id == "invalid":
                self.send_json(400, {"error": "A valid user id is required in the URL"})
                return

            run_query("DELETE FROM users WHERE id=%s", (user_id,))
            self.send_json(200, {"message": "Deleted"})
        except Exception as e:
            self.send_json(500, {"error": "Server error", "detail": str(e)})


print(f"Server running on port {PORT}")
HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
