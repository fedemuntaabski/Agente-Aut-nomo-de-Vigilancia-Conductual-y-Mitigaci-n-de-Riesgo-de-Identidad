import hmac
import hashlib
import os
import json

class HMACIntegrity:
    def __init__(self, secret_key: bytes = None):
        # In production, load this from a secure environment variable
        env_key = os.getenv("HMAC_SECRET_KEY", "dev_secret_key")
        self.secret_key = secret_key or env_key.encode('utf-8')

    def generate_signature(self, payload: dict) -> str:
        """
        Generates an HMAC SHA-256 signature for the given payload.
        """
        # Ensure consistent serialization
        message = json.dumps(payload, sort_keys=True).encode('utf-8')
        signature = hmac.new(self.secret_key, message, hashlib.sha256).hexdigest()
        return signature

    def verify_signature(self, payload: dict, signature: str) -> bool:
        """
        Verifies the HMAC signature of the payload.
        """
        expected_signature = self.generate_signature(payload)
        return hmac.compare_digest(expected_signature, signature)
