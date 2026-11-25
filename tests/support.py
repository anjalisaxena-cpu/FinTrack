import os
import re
import secrets
import sqlite3
import tempfile
import unittest

if not os.environ.get("FINTRACK_SECRET_KEY") or os.environ.get("FINTRACK_SECRET_KEY") == "change-me":
    os.environ["FINTRACK_SECRET_KEY"] = "test-" + secrets.token_hex(32)

from app import app, create_database


class IsolatedDatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.original_database = app.config["DATABASE"]
        self.original_testing = app.config.get("TESTING", False)
        self.temp_dir = tempfile.TemporaryDirectory()
        app.config["DATABASE"] = os.path.join(self.temp_dir.name, "fintrack-test.db")
        app.config["TESTING"] = True
        create_database()
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO users (id, name, email, password_hash) VALUES (?, ?, ?, ?)",
            (1, "Test User", "test@example.com", "not-a-password-hash"),
        )
        connection.commit()
        connection.close()

    def tearDown(self):
        app.config["DATABASE"] = self.original_database
        app.config["TESTING"] = self.original_testing
        self.temp_dir.cleanup()

    def read_rows(self, query, parameters=()):
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        rows = connection.execute(query, parameters).fetchall()
        connection.close()
        return rows

    def csrf_token(self, client, path="/login"):
        response = client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(
            r'<input[^>]*name="csrf_token"[^>]*value="([^"]+)"',
            response.get_data(as_text=True),
        )
        self.assertIsNotNone(match)
        return match.group(1)
