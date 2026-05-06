import hashlib
import os

class PIIAnonymizer:
    def __init__(self, salt: bytes = None):
        # Use provided salt or generate a persistent one from env in production
        self.salt = salt or os.getenv("ANONYMIZATION_SALT", b"default_static_salt_for_dev")
        if isinstance(self.salt, str):
            self.salt = self.salt.encode('utf-8')

    def anonymize(self, pii_data: str) -> str:
        """
        Anonymizes PII data using SHA-256 and a cryptographic salt.
        """
        data_bytes = pii_data.encode('utf-8')
        hasher = hashlib.sha256()
        hasher.update(self.salt + data_bytes)
        return hasher.hexdigest()
