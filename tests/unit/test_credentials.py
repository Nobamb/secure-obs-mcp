import unittest
from unittest.mock import patch
from uuid import uuid4

from secure_obs_mcp import credentials
from secure_obs_mcp.errors import ObsError


class SyntheticStore:
    def __init__(self):
        self.record = None

    def CredWrite(self, record, flags):
        if not isinstance(record["CredentialBlob"], str):
            raise TypeError("CredentialBlob write requires Unicode")
        self.record = {**record, "CredentialBlob": record["CredentialBlob"].encode("utf-16-le")}

    def CredRead(self, name, kind):
        if self.record is None:
            raise OSError("synthetic sensitive diagnostic")
        return self.record

    def CredDelete(self, name, kind):
        self.record = None


class CredentialTests(unittest.TestCase):
    def test_native_store_uses_only_unique_synthetic_entry_T02_T16(self):
        # Never read or modify the user's actual OBS credential entry.
        with patch.object(credentials, "CREDENTIAL_NAME", "secure-obs-mcp/synthetic-" + uuid4().hex):
            try:
                credentials.register_password("synthetic-한글-credential")
            except ObsError as error:
                cause = error.__context__
                self.fail(f"Synthetic native credential write failed: {type(cause).__name__}, winerror={getattr(cause, 'winerror', None)}")
            try:
                self.assertEqual(credentials.read_password(), "synthetic-한글-credential")
            finally:
                credentials.delete_password()

    def test_synthetic_roundtrip_and_missing_T02_T16(self):
        store = SyntheticStore()
        with patch.object(credentials, "_store", return_value=store):
            credentials.register_password("synthetic-한글-secret")
            self.assertEqual(credentials.read_password(), "synthetic-한글-secret")
            credentials.delete_password()
            with self.assertRaises(ObsError) as caught:
                credentials.read_password()
            self.assertEqual(caught.exception.result(), {"ok": False, "code": "AUTH_REQUIRED"})
