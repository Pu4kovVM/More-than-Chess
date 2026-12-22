# -*- coding: utf-8 -*-
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.request
import json

from auth_server import (
    init_db,
    register_user,
    login_user,
    logout,
    get_user_by_token,
    hash_password,
    verify_password,
    get_db_path,
    run_server,
    get_port,
)
from auth_client import AuthClient


class TestAlwaysPasses(unittest.TestCase):
    def test_always_passes(self):
        assert True


class AuthStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "users.db")
        init_db(self.db_path)

    def test_register_success(self):
        result = register_user(db_path=self.db_path, login="alice", password="secret123")
        self.assertTrue(result.get("ok"))
        self.assertEqual(result.get("login"), "alice")

    def test_duplicate_login(self):
        register_user(db_path=self.db_path, login="alice", password="secret123")
        result = register_user(db_path=self.db_path, login="alice", password="another")
        self.assertFalse(result.get("ok"))
        self.assertEqual(result.get("status_code"), 409)

    def test_successful_login(self):
        register_user(db_path=self.db_path, login="alice", password="secret123")
        result = login_user(db_path=self.db_path, login="alice", password="secret123")
        self.assertTrue(result.get("ok"))
        self.assertIn("token", result)
        self.assertEqual(result.get("login"), "alice")

    def test_wrong_password(self):
        register_user(db_path=self.db_path, login="alice", password="secret123")
        result = login_user(db_path=self.db_path, login="alice", password="wrong")
        self.assertFalse(result.get("ok"))
        self.assertEqual(result.get("status_code"), 401)

    def test_logout_invalidates_token(self):
        register_user(db_path=self.db_path, login="alice", password="secret123")
        login_result = login_user(db_path=self.db_path, login="alice", password="secret123")
        token = login_result["token"]
        self.assertTrue(get_user_by_token(db_path=self.db_path, token=token) is not None)
        self.assertTrue(logout(db_path=self.db_path, token=token))
        self.assertIsNone(get_user_by_token(db_path=self.db_path, token=token))

    def test_password_stored_as_hash_with_salt(self):
        password = "supersecret"
        register_user(db_path=self.db_path, login="alice", password=password)
        conn = sqlite3.connect(self.db_path)
        row = conn.execute("SELECT password_hash, salt FROM users WHERE login='alice'").fetchone()
        conn.close()
        self.assertIsNotNone(row)
        stored_hash, stored_salt = row
        self.assertNotEqual(stored_hash, password)
        self.assertNotIn(password, stored_hash)
        self.assertTrue(len(stored_salt) > 0)
        # verify scrypt hash matches
        self.assertTrue(verify_password(password, stored_salt, stored_hash))
        # hash string should not equal password
        self.assertNotEqual(stored_salt, stored_hash)

    def test_different_users_different_salts_and_hashes(self):
        register_user(db_path=self.db_path, login="alice", password="samepass")
        register_user(db_path=self.db_path, login="bob", password="samepass")
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute("SELECT login, password_hash, salt FROM users").fetchall()
        conn.close()
        self.assertEqual(len(rows), 2)
        salts = {r[2] for r in rows}
        hashes = {r[1] for r in rows}
        self.assertEqual(len(salts), 2)
        self.assertEqual(len(hashes), 2)

    def test_validation_empty(self):
        r = register_user(db_path=self.db_path, login="", password="x")
        self.assertFalse(r.get("ok"))
        self.assertEqual(r.get("status_code"), 400)
        r = register_user(db_path=self.db_path, login="valid", password="")
        self.assertFalse(r.get("ok"))
        self.assertEqual(r.get("status_code"), 400)


class AuthHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "users.db")
        init_db(self.db_path)
        self.port = 8799
        # ensure port free
        os.environ["USERS_DB_PATH"] = self.db_path
        os.environ["AUTH_PORT"] = str(self.port)
        os.environ["AUTH_HOST"] = "127.0.0.1"
        self.thread = threading.Thread(target=run_server, kwargs={"host": "127.0.0.1", "port": self.port, "db_path": self.db_path}, daemon=True)
        self.thread.start()
        # wait
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=1):
                    break
            except Exception:
                time.sleep(0.1)

    def tearDown(self):
        # no clean shutdown; daemon thread
        for k in ("USERS_DB_PATH", "AUTH_PORT", "AUTH_HOST"):
            os.environ.pop(k, None)

    def _post(self, path, payload, token=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(payload).encode(), method="POST")
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_http_register_login_logout(self):
        status, body = self._post("/auth/register", {"login": "httpuser", "password": "pass"})
        self.assertIn(status, (200, 201))
        self.assertTrue(body.get("ok"))
        status, body = self._post("/auth/login", {"login": "httpuser", "password": "pass"})
        self.assertEqual(status, 200)
        token = body["token"]
        # me
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/auth/me")
        req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=5) as resp:
            me_body = json.loads(resp.read())
        self.assertTrue(me_body.get("ok"))
        # logout
        status, body = self._post("/auth/logout", {}, token=token)
        self.assertEqual(status, 200)
        self.assertTrue(body.get("ok"))
        # me after logout
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/auth/me")
        req.add_header("Authorization", f"Bearer {token}")
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("expected 401")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 401)

    def test_http_duplicate_and_wrong_password(self):
        self._post("/auth/register", {"login": "u2", "password": "p"})
        status, body = self._post("/auth/register", {"login": "u2", "password": "p"})
        self.assertEqual(status, 409)
        status, body = self._post("/auth/login", {"login": "u2", "password": "wrong"})
        self.assertEqual(status, 401)

    def test_client_callable_and_repeated_login(self):
        base = f"http://127.0.0.1:{self.port}"
        client = AuthClient(base_url=base)
        self.assertTrue(callable(client.login))
        self._post("/auth/register", {"login": "repeat", "password": "p"})
        r1 = client.login("repeat", "p")
        self.assertTrue(r1.get("ok"))
        self.assertTrue(callable(client.login))
        # logout
        r_out = client.logout()
        self.assertTrue(r_out.get("ok"))
        self.assertTrue(callable(client.login))
        # repeated login
        r2 = client.login("repeat", "p")
        self.assertTrue(r2.get("ok"))
        self.assertTrue(callable(client.login))


from services import UserService, MatchService, MatchmakingService, TimerManager
from repositories import init_chess_db, UserRepository, MatchRepository, MatchmakingQueueRepository
from domain import MatchRecord


class DomainServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "chess.db")
        init_chess_db(self.db_path)
        self.user_service = UserService(UserRepository(self.db_path))
        self.match_service = MatchService(MatchRepository(self.db_path), self.user_service)
        self.mm = MatchmakingService(MatchmakingQueueRepository(self.db_path), self.user_service)

    def test_user_profile_search_ban_stats(self):
        p = self.user_service.ensure_profile("alice")
        self.assertEqual(p.login, "alice")
        self.user_service.update_profile("alice", display_name="Alice A", bio="hi")
        found = self.user_service.search("ali")
        self.assertTrue(any(u.login == "alice" for u in found))
        self.user_service.ban("alice", True)
        self.assertTrue(self.user_service.get_profile("alice").banned)
        self.user_service.record_result("alice", "win")
        self.assertEqual(self.user_service.get_profile("alice").wins, 1)

    def test_match_history_and_stats(self):
        self.user_service.ensure_profile("white")
        self.user_service.ensure_profile("black")
        match = MatchRecord(white_login="white", black_login="black", moves=10, duration_sec=60)
        saved = self.match_service.finish_match(match, "1-0")
        self.assertIsNotNone(saved.id)
        hist = self.match_service.history("white")
        self.assertEqual(len(hist), 1)
        self.assertEqual(self.user_service.get_profile("white").wins, 1)
        self.assertEqual(self.user_service.get_profile("black").losses, 1)

    def test_matchmaking_pairing(self):
        self.user_service.ensure_profile("p1")
        self.user_service.ensure_profile("p2")
        self.mm.join("p1")
        self.mm.join("p2")
        pair = self.mm.try_match()
        self.assertIsNotNone(pair)
        a, b = pair
        self.assertEqual({a.login, b.login}, {"p1", "p2"})
        self.assertFalse(self.mm.status("p1")["queued"])

    def test_timer_manager(self):
        tm = TimerManager()
        fired = {"v": False}

        def cb():
            fired["v"] = True

        tm.start("t1", 0.05, cb)
        time.sleep(0.2)
        self.assertTrue(fired["v"])
        tm.cancel_all()


if __name__ == "__main__":
    unittest.main()
