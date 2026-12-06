import os
import unittest
from unittest.mock import patch

import cloud_uploader
import cloud_cleanup
from database import _tenant_query


class TenantQueryTests(unittest.TestCase):
    def test_legacy_queries_only_unowned_rows(self):
        query = type("Query", (), {
            "is_": lambda self, column, value: ("is", column, value),
            "eq": lambda self, column, value: ("eq", column, value),
        })()
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(_tenant_query(query), ("is", "user_id", "null"))

    def test_tenant_queries_are_owner_scoped(self):
        query = type("Query", (), {
            "is_": lambda self, column, value: ("is", column, value),
            "eq": lambda self, column, value: ("eq", column, value),
        })()
        with patch.dict(os.environ, {"REELSPILOT_USER_ID": "user-a"}, clear=True):
            self.assertEqual(_tenant_query(query), ("eq", "user_id", "user-a"))


class TenantStorageTests(unittest.TestCase):
    @patch("cloud_uploader.get_supabase")
    def test_signed_url_rejects_another_users_path(self, get_supabase):
        with patch.dict(os.environ, {"REELSPILOT_USER_ID": "user-a"}, clear=True):
            with self.assertRaisesRegex(ValueError, "does not belong"):
                cloud_uploader.get_video_url("clip.mp4", "user-b/clip.mp4")
        get_supabase.assert_not_called()

    @patch("cloud_uploader.get_supabase")
    def test_signed_url_rejects_parent_path(self, get_supabase):
        with patch.dict(os.environ, {"REELSPILOT_USER_ID": "user-a"}, clear=True):
            with self.assertRaises(ValueError):
                cloud_uploader.get_video_url("clip.mp4", "user-a/../clip.mp4")
        get_supabase.assert_not_called()

    @patch("cloud_cleanup.get_database")
    def test_cleanup_rejects_another_users_path(self, get_database):
        reel = {
            "status": "published", "instagram_media_id": "ig",
            "youtube_status": "published", "youtube_video_id": "yt",
        }
        with patch.dict(os.environ, {"REELSPILOT_USER_ID": "user-a"}, clear=True):
            with self.assertRaisesRegex(ValueError, "another workspace"):
                cloud_cleanup.delete_published_video("user-b/clip.mp4", reel)
        get_database.assert_not_called()


if __name__ == "__main__":
    unittest.main()
