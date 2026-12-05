import os
import unittest
from unittest.mock import MagicMock, patch

import cloud_cleanup
import youtube_publisher


class CloudCleanupTests(unittest.TestCase):
    def _published_reel(self):
        return {
            "status": "published",
            "instagram_media_id": "ig-media-123",
            "youtube_status": "published",
            "youtube_video_id": "yt-video-123",
        }

    @patch("cloud_cleanup.get_database")
    def test_cleanup_requires_both_platform_confirmations(self, get_database):
        reel = self._published_reel()
        reel["youtube_status"] = "pending"
        with self.assertRaises(RuntimeError):
            cloud_cleanup.delete_published_video("clip.mp4", reel)
        get_database.assert_not_called()

    @patch("cloud_cleanup.get_database")
    def test_cleanup_requires_matching_storage_deletion_response(self, get_database):
        storage = MagicMock()
        storage.from_.return_value.remove.return_value = [{"name": "other.mp4"}]
        get_database.return_value.storage = storage

        with self.assertRaises(RuntimeError):
            cloud_cleanup.delete_published_video("clip.mp4", self._published_reel())

    @patch("cloud_cleanup.get_database")
    def test_cleanup_accepts_confirmed_matching_deletion(self, get_database):
        storage = MagicMock()
        storage.from_.return_value.remove.return_value = [{"name": "clip.mp4"}]
        get_database.return_value.storage = storage

        self.assertIs(
            cloud_cleanup.delete_published_video("clip.mp4", self._published_reel()),
            True,
        )


class YouTubeOAuthTests(unittest.TestCase):
    @patch.dict(os.environ, {
        "YOUTUBE_CLIENT_ID": "client-id",
        "YOUTUBE_CLIENT_SECRET": "client-secret",
        "YOUTUBE_REFRESH_TOKEN": "refresh-token",
    })
    @patch("youtube_publisher.build")
    @patch("youtube_publisher.Credentials")
    @patch("youtube_publisher.Request")
    def test_oauth_refresh_happens_before_service_creation(
        self, request_class, credentials_class, build
    ):
        credentials = credentials_class.return_value
        youtube_publisher.get_youtube_service()
        credentials.refresh.assert_called_once_with(request_class.return_value)
        build.assert_called_once()

    @patch.dict(os.environ, {
        "YOUTUBE_CLIENT_ID": "client-id",
        "YOUTUBE_CLIENT_SECRET": "client-secret",
        "YOUTUBE_REFRESH_TOKEN": "refresh-token",
    })
    @patch("youtube_publisher.build")
    @patch("youtube_publisher.Credentials")
    @patch("youtube_publisher.Request")
    def test_oauth_refresh_failure_stops_before_service_creation(
        self, request_class, credentials_class, build
    ):
        credentials_class.return_value.refresh.side_effect = RuntimeError("invalid_grant")
        with self.assertRaisesRegex(RuntimeError, "invalid_grant"):
            youtube_publisher.get_youtube_service()
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
