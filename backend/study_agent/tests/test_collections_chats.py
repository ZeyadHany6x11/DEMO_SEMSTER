"""Course groups (collections) and multi-chat persistence tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.study_agent import store


class CollectionsChatsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.patch = patch.object(
            store, "STUDY_DB_PATH", Path(self.temp.name) / "study.sqlite3")
        self.patch.start()
        store.initialize()
        self.owner = "student-1"
        self.other = "student-2"
        self.files = [
            store.create_file(
                owner_id=self.owner, filename=f"Lecture {n}.pdf",
                mime_type="application/pdf", size_bytes=100,
                storage_key=f"key-{n}")
            for n in (1, 2, 3)
        ]

    def tearDown(self) -> None:
        self.patch.stop()
        self.temp.cleanup()

    def test_group_lifecycle_add_remove_rename(self) -> None:
        group = store.create_collection(self.owner, "Data Structures")
        self.assertEqual(group["file_ids"], [])

        updated = store.add_files_to_collection(
            self.owner, group["id"], [f["id"] for f in self.files[:2]])
        self.assertEqual(updated["file_count"], 2)
        self.assertEqual(set(updated["file_ids"]),
                         {f["id"] for f in self.files[:2]})
        listed = store.list_collections(self.owner)
        self.assertEqual(listed[0]["file_count"], 2)
        self.assertEqual(
            store.get_file(self.owner, self.files[0]["id"])["collection_id"],
            group["id"])

        renamed = store.rename_collection(self.owner, group["id"], "DS Course")
        self.assertEqual(renamed["name"], "DS Course")

        updated = store.remove_file_from_collection(
            self.owner, group["id"], self.files[0]["id"])
        self.assertEqual(updated["file_count"], 1)
        self.assertIsNone(
            store.get_file(self.owner, self.files[0]["id"])["collection_id"])

    def test_file_moves_between_groups_and_ownership_is_enforced(self) -> None:
        first = store.create_collection(self.owner, "Course A")
        second = store.create_collection(self.owner, "Course B")
        store.add_files_to_collection(self.owner, first["id"], [self.files[0]["id"]])
        store.add_files_to_collection(self.owner, second["id"], [self.files[0]["id"]])
        self.assertEqual(store.get_collection(self.owner, first["id"])["file_count"], 0)
        self.assertEqual(store.get_collection(self.owner, second["id"])["file_count"], 1)

        # Another student cannot touch the group or steal the file into theirs.
        self.assertIsNone(store.rename_collection(self.other, second["id"], "Hacked"))
        foreign = store.create_collection(self.other, "Foreign")
        store.add_files_to_collection(self.other, foreign["id"], [self.files[0]["id"]])
        self.assertEqual(store.get_collection(self.other, foreign["id"])["file_count"], 0)
        self.assertEqual(store.get_collection(self.owner, second["id"])["file_count"], 1)

    def test_chats_keep_own_scope_title_and_auto_title(self) -> None:
        group = store.create_collection(self.owner, "NLP")
        store.add_files_to_collection(
            self.owner, group["id"], [f["id"] for f in self.files])
        chat_a = store.create_conversation(
            self.owner, "New chat", store.get_collection(self.owner, group["id"])["file_ids"])
        chat_b = store.create_conversation(self.owner, "Exam prep", [self.files[0]["id"]])

        store.append_message(self.owner, chat_a["id"], "user",
                             "Explain tokenization from lecture 1 please")
        titles = {c["id"]: c["title"] for c in store.list_conversations(self.owner)}
        self.assertEqual(titles[chat_a["id"]],
                         "Explain tokenization from lecture 1 please")
        self.assertEqual(titles[chat_b["id"]], "Exam prep")

        renamed = store.rename_conversation(self.owner, chat_b["id"], "Midterm prep")
        self.assertEqual(renamed["title"], "Midterm prep")

        scoped = store.set_conversation_files(
            self.owner, chat_b["id"], [self.files[1]["id"], self.files[2]["id"]])
        self.assertEqual(set(scoped["file_ids"]),
                         {self.files[1]["id"], self.files[2]["id"]})
        # The other chat's scope is untouched.
        self.assertEqual(len(store.get_conversation(self.owner, chat_a["id"])["file_ids"]), 3)
        self.assertIsNone(store.rename_conversation(self.other, chat_a["id"], "Nope"))


if __name__ == "__main__":
    unittest.main()
