import os
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from pydantic import ValidationError

from web.server import GenerateRequest, ProfileUpdate, decrypt_token, encrypt_token


class OAuthEncryptionTests(unittest.TestCase):
    def test_provider_tokens_are_encrypted_and_round_trip(self):
        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"OAUTH_ENCRYPTION_KEY": key}, clear=True):
            encrypted = encrypt_token("provider-secret-token")
            self.assertNotEqual(encrypted, "provider-secret-token")
            self.assertEqual(decrypt_token(encrypted), "provider-secret-token")

    def test_missing_encryption_key_fails_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(Exception):
                encrypt_token("must-not-be-stored-in-plain-text")


class RequestValidationTests(unittest.TestCase):
    def test_generation_options_are_allowlisted(self):
        request = GenerateRequest(prompt="Explain a useful psychology concept.")
        self.assertEqual(request.category, "psychology")
        with self.assertRaises(ValidationError):
            GenerateRequest(prompt="Explain a useful psychology concept.", style="run arbitrary instructions")

    def test_profile_tone_is_allowlisted(self):
        with self.assertRaises(ValidationError):
            ProfileUpdate(tone="inject arbitrary prompt text")


if __name__ == "__main__":
    unittest.main()
