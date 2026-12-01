import base64
import hashlib
import os
from django.conf import settings
from cryptography.fernet import Fernet

def _get_fernet_instance():
    # Use dedicated DELTA_ENCRYPTION_KEY if provided, or derive securely from Django SECRET_KEY
    encryption_key = os.getenv('DELTA_ENCRYPTION_KEY')
    if not encryption_key:
        secret = getattr(settings, 'SECRET_KEY', 'default-django-tradetracker-secret-key-salt')
        encryption_key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode('utf-8')).digest())
    elif isinstance(encryption_key, str):
        # Ensure it's valid 32-byte base64
        try:
            Fernet(encryption_key.encode('utf-8'))
            encryption_key = encryption_key.encode('utf-8')
        except Exception:
            encryption_key = base64.urlsafe_b64encode(hashlib.sha256(encryption_key.encode('utf-8')).digest())
    return Fernet(encryption_key)

def encrypt_secret(plain_text: str) -> str:
    """Encrypt a broker API secret into a Fernet ciphertext token."""
    if not plain_text:
        return ""
    cipher = _get_fernet_instance()
    return cipher.encrypt(plain_text.encode('utf-8')).decode('utf-8')

def decrypt_secret(cipher_text: str) -> str:
    """Decrypt a Fernet ciphertext token back into plain API secret."""
    if not cipher_text:
        return ""
    cipher = _get_fernet_instance()
    try:
        return cipher.decrypt(cipher_text.encode('utf-8')).decode('utf-8')
    except Exception as e:
        raise ValueError("Failed to decrypt broker credentials. Secret key mismatch or corrupted data.") from e
