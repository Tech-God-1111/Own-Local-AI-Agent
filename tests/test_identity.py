import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from dashboard.identity import (
    IdentityStore, AuthenticationError, AuthorizationError, ValidationError,
)


class IdentityStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.setup_file = root / "profile_setup.key"
        self.store = IdentityStore(root / "profiles.sqlite3", self.setup_file)
        self.setup_key = self.setup_file.read_text(encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def make_owner(self):
        return self.store.setup_owner(
            self.setup_key, "owner01", "correct horse battery staple", "Owner"
        )

    def test_first_run_setup_is_one_time(self):
        self.assertTrue(self.store.needs_setup)
        owner = self.make_owner()
        self.assertEqual(owner["role"], "owner")
        self.assertFalse(self.store.needs_setup)
        self.assertFalse(self.setup_file.exists())
        with self.assertRaises((AuthenticationError, AuthorizationError)):
            self.store.setup_owner(self.setup_key, "owner02",
                                   "another correct password", "Second")

    def test_password_login_and_logout_revokes_session(self):
        self.make_owner()
        token, profile = self.store.login("OWNER01", "correct horse battery staple")
        self.assertEqual(profile["role"], "owner")
        self.assertEqual(self.store.authenticate(token)["id"], profile["id"])
        self.assertTrue(self.store.logout(token))
        self.assertIsNone(self.store.authenticate(token))
        self.assertFalse(self.store.logout(token))

    def test_expired_session_is_rejected(self):
        self.make_owner()
        with patch("dashboard.identity._SESSION_TTL", -1):
            token, _ = self.store.login("owner01", "correct horse battery staple")
        self.assertIsNone(self.store.authenticate(token))

    def test_wrong_password_is_rejected(self):
        self.make_owner()
        with self.assertRaises(AuthenticationError):
            self.store.login("owner01", "incorrect password")

    def test_owner_can_create_user_and_user_cannot_administer(self):
        owner = self.make_owner()
        user = self.store.create_profile(owner, "guest01", "a sufficiently long password")
        self.assertEqual(user["role"], "user")
        with self.assertRaises(AuthorizationError):
            self.store.list_profiles(user)
        with self.assertRaises(AuthorizationError):
            self.store.create_profile(user, "guest02", "another sufficiently long password")

    def test_disable_profile_revokes_existing_sessions(self):
        owner = self.make_owner()
        user = self.store.create_profile(owner, "guest01", "a sufficiently long password")
        token, _ = self.store.login("guest01", "a sufficiently long password")
        self.store.set_profile_active(owner, user["id"], False)
        self.assertIsNone(self.store.authenticate(token))
        with self.assertRaises(AuthenticationError):
            self.store.login("guest01", "a sufficiently long password")

    def test_password_policy(self):
        with self.assertRaises(ValidationError):
            self.store.setup_owner(self.setup_key, "x", "short", "Bad")


if __name__ == "__main__":
    unittest.main()
