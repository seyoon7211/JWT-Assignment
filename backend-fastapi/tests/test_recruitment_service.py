import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

_temp_dir = tempfile.TemporaryDirectory()
os.environ["DB_FILE"] = str(Path(_temp_dir.name) / "test.sqlite")

import store
import users
from errors import ApiError
import recruitment_service


def ensure_user(name, email):
    user = store.get_user_by_email(email)
    if user is None:
        users.create_account(name, email, "TestPass123!")
    user = store.get_user_by_email(email)
    return users.find_public(user["id"])


class RecruitmentServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner = ensure_user("Alice", "alice@class.test")
        cls.applicant = ensure_user("Bob", "bob@class.test")
        cls.other_applicant = ensure_user("Charlie", "charlie@test.local")

    def setUp(self):
        with store.connect() as db:
            db.execute("DELETE FROM posts")
            db.execute("DROP TRIGGER IF EXISTS fail_reject_pending")

    def create_recruitment(self, capacity=2):
        return store.create_post(
            {
                "title": "Test game project",
                "content": "Looking for teammates",
                "capacity": capacity,
            },
            self.owner["id"],
        )

    def install_rejection_failure(self):
        with store.connect() as db:
            db.execute(
                """
                CREATE TRIGGER fail_reject_pending
                BEFORE UPDATE OF status ON applications
                WHEN NEW.status='REJECTED'
                BEGIN
                    SELECT RAISE(ABORT, 'injected rejection failure');
                END
                """
            )

    def remove_rejection_failure(self):
        with store.connect() as db:
            db.execute("DROP TRIGGER IF EXISTS fail_reject_pending")

    def test_duplicate_application_is_rejected(self):
        post = self.create_recruitment()
        recruitment_service.apply(self.applicant["id"], post["id"])

        with self.assertRaises(ApiError) as result:
            recruitment_service.apply(self.applicant["id"], post["id"])

        self.assertEqual(result.exception.status, 409)
        self.assertEqual(result.exception.code, "ALREADY_APPLIED")

    def test_non_owner_cannot_decide_application(self):
        post = self.create_recruitment()
        application = recruitment_service.apply(
            self.applicant["id"],
            post["id"],
        )

        with self.assertRaises(ApiError) as result:
            recruitment_service.decide(
                self.applicant["id"],
                application["id"],
                "ACCEPTED",
            )

        self.assertEqual(result.exception.status, 403)
        self.assertEqual(
            store.get_application(application["id"])["status"],
            "PENDING",
        )

    def test_full_capacity_closes_recruitment_and_rejects_pending(self):
        post = self.create_recruitment(capacity=1)
        first = recruitment_service.apply(
            self.applicant["id"],
            post["id"],
        )
        waiting = recruitment_service.apply(
            self.other_applicant["id"],
            post["id"],
        )

        result = recruitment_service.decide(
            self.owner["id"],
            first["id"],
            "ACCEPTED",
        )

        self.assertTrue(result["autoClosed"])
        self.assertEqual(result["post"]["status"], "CLOSED")
        self.assertEqual(result["post"]["acceptedCount"], 1)
        self.assertEqual(
            store.get_application(waiting["id"])["status"],
            "REJECTED",
        )

    def test_applicant_can_cancel_own_pending_application(self):
        post = self.create_recruitment()
        application = recruitment_service.apply(
            self.applicant["id"],
            post["id"],
        )

        cancelled = recruitment_service.cancel(
            self.applicant["id"],
            application["id"],
        )

        self.assertEqual(cancelled["status"], "CANCELLED")

    def test_cancelled_applicant_cannot_apply_again(self):
        post = self.create_recruitment()
        application = recruitment_service.apply(
            self.applicant["id"],
            post["id"],
        )
        recruitment_service.cancel(
            self.applicant["id"],
            application["id"],
        )

        with self.assertRaises(ApiError) as result:
            recruitment_service.apply(self.applicant["id"], post["id"])

        self.assertEqual(result.exception.status, 409)
        self.assertEqual(result.exception.code, "ALREADY_APPLIED")

    def test_capacity_approval_rolls_back_all_changes_on_failure(self):
        post = self.create_recruitment(capacity=1)
        accepted_candidate = recruitment_service.apply(
            self.applicant["id"],
            post["id"],
        )
        waiting_candidate = recruitment_service.apply(
            self.other_applicant["id"],
            post["id"],
        )
        self.install_rejection_failure()

        try:
            with self.assertRaises(sqlite3.IntegrityError):
                recruitment_service.decide(
                    self.owner["id"],
                    accepted_candidate["id"],
                    "ACCEPTED",
                )
        finally:
            self.remove_rejection_failure()

        unchanged_post = store.get_post(post["id"])
        self.assertEqual(unchanged_post["status"], "OPEN")
        self.assertEqual(unchanged_post["acceptedCount"], 0)
        self.assertEqual(
            store.get_application(accepted_candidate["id"])["status"],
            "PENDING",
        )
        self.assertEqual(
            store.get_application(waiting_candidate["id"])["status"],
            "PENDING",
        )

    def test_manual_close_rolls_back_if_pending_rejection_fails(self):
        post = self.create_recruitment()
        pending = recruitment_service.apply(
            self.applicant["id"],
            post["id"],
        )
        self.install_rejection_failure()

        try:
            with self.assertRaises(sqlite3.IntegrityError):
                recruitment_service.close(self.owner["id"], post["id"])
        finally:
            self.remove_rejection_failure()

        unchanged_post = store.get_post(post["id"])
        self.assertEqual(unchanged_post["status"], "OPEN")
        self.assertIsNone(unchanged_post["closedAt"])
        self.assertEqual(
            store.get_application(pending["id"])["status"],
            "PENDING",
        )


if __name__ == "__main__":
    unittest.main()
