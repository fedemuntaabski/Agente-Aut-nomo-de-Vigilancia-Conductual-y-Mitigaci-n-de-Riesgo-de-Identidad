import hashlib
import hmac
import os

# For a production application, these secrets should be loaded from environment variables 
# or a secure vault, NOT hardcoded.
# We expect the salt and key to be stored in secure files excluded by .gitignore.
SALT_PATH = os.path.join(os.path.dirname(__file__), "keys", "pii_salt.bin")
HMAC_KEY_PATH = os.path.join(os.path.dirname(__file__), "keys", "hmac_key.bin")

def _get_secret(path: str, default: bytes) -> bytes:
    """Helper to load a secret from a file, creating a default if missing."""
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    else:
        # In a real setup, do not automatically generate these in code without warning.
        # This is for the code stub functionality.
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(default)
        return default

# Load or generate dummy secrets for the stub
PII_SALT = _get_secret(SALT_PATH, os.urandom(16))
HMAC_SECRET = _get_secret(HMAC_KEY_PATH, os.urandom(32))

def hash_uid(uid: str) -> str:
    """
    Identity Protection: Performs SHA-256 Hashing with Salt on a uid field.
    This prevents raw user identifiers from being exposed in logs or databases.
    """
    if not uid:
        return ""
    
    # Encode UID to bytes, prepend salt, and hash
    hasher = hashlib.sha256()
    hasher.update(PII_SALT)
    hasher.update(uid.encode('utf-8'))
    
    return hasher.hexdigest()

def generate_risk_signature(uid_hash: str, risk_score: float, timestamp: str) -> str:
    """
    Integrity: Generates an HMAC-SHA256 signature for a Risk Score update.
    This prevents database tampering.
    """
    message = f"{uid_hash}:{risk_score}:{timestamp}".encode('utf-8')
    signature = hmac.new(HMAC_SECRET, message, hashlib.sha256).hexdigest()
    return signature

def verify_risk_signature(uid_hash: str, risk_score: float, timestamp: str, signature: str) -> bool:
    """
    Integrity: Verifies the HMAC-SHA256 signature of a Risk Score update.
    """
    expected_signature = generate_risk_signature(uid_hash, risk_score, timestamp)
    return hmac.compare_digest(expected_signature, signature)
