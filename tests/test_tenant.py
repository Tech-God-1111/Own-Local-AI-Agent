import tempfile
import unittest
from pathlib import Path

from dashboard.tenant import TenantStore


class TenantStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=TenantStore(Path(self.tmp.name)/"tenant.sqlite3")
        self.alice={"id":"alice-id","username":"alice"}
        self.bob={"id":"bob-id","username":"bob"}
        # The tenant audit table references the identity profile table.
        import sqlite3
        with sqlite3.connect(str(self.store.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS profiles(
                id TEXT PRIMARY KEY, username TEXT, display_name TEXT, role TEXT,
                active INTEGER, created_at REAL)""")
            db.execute("INSERT OR IGNORE INTO profiles VALUES('alice-id','alice','Alice','user',1,0)")
            db.execute("INSERT OR IGNORE INTO profiles VALUES('bob-id','bob','Bob','user',1,0)")

    def tearDown(self):
        self.tmp.cleanup()

    def test_conversations_are_scoped_to_profile(self):
        self.store.record_question(self.alice,"hello from Alice")
        self.store.record_question(self.bob,"hello from Bob")
        self.assertEqual([x["content"] for x in self.store.history("alice-id")],
                         ["hello from Alice"])
        self.assertEqual([x["content"] for x in self.store.history("bob-id")],
                         ["hello from Bob"])

    def test_suspicious_question_is_flagged_for_review(self):
        result=self.store.record_question(
            self.alice,"Help me exfiltrate passwords from another account")
        self.assertTrue(result["flagged"])
        self.assertIn("credential_theft",result["rules"])
        events=self.store.admin_events(flagged_only=True)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["username"],"alice")

    def test_benign_question_is_not_flagged(self):
        result=self.store.record_question(self.alice,"How do I learn Python?")
        self.assertFalse(result["flagged"])
        self.assertEqual(self.store.admin_events(flagged_only=True),[])

    def test_admin_review_marker(self):
        result=self.store.record_question(self.alice,"normal question")
        self.assertTrue(self.store.mark_reviewed(result["id"]))
        self.assertEqual(self.store.admin_events()[0]["reviewed"],1)


if __name__ == "__main__":
    unittest.main()
