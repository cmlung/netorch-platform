"""
Encryption service for sensitive data

Provides encryption and decryption functionality using Fernet symmetric encryption.
Used for encrypting credentials, API keys, and other sensitive information.
"""

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class EncryptionService:
    """Service for encrypting and decrypting sensitive data using Fernet"""

    def __init__(self, encryption_key: str | None = None):
        """
        Initialize encryption service with encryption key

        Args:
            encryption_key: Base64-encoded Fernet key. If None, loads from settings.

        Raises:
            ValueError: If encryption key is invalid or not provided
        """
        # Use provided key, or fall back to settings
        # Note: empty string is treated as invalid
        if encryption_key is None:
            key = settings.encryption_key
        else:
            key = encryption_key

        if not key:
            raise ValueError("Encryption key must be provided")

        try:
            # Ensure key is bytes
            key_bytes = key.encode() if isinstance(key, str) else key
            self.fernet = Fernet(key_bytes)
        except Exception as e:
            raise ValueError(f"Invalid encryption key: {e}")

    def encrypt(self, data: str) -> bytes:
        """
        Encrypt plaintext data

        Args:
            data: Plaintext string to encrypt

        Returns:
            Encrypted data as bytes

        Raises:
            ValueError: If data is empty or None
            Exception: If encryption fails
        """
        if not data:
            raise ValueError("Data to encrypt cannot be empty")

        try:
            return self.fernet.encrypt(data.encode())
        except Exception as e:
            raise Exception(f"Encryption failed: {e}")

    def decrypt(self, encrypted_data: bytes) -> str:
        """
        Decrypt encrypted data

        Args:
            encrypted_data: Encrypted data as bytes

        Returns:
            Decrypted plaintext string

        Raises:
            ValueError: If encrypted_data is empty or None
            InvalidToken: If decryption fails (invalid key or corrupted data)
            Exception: If decryption fails for other reasons
        """
        if not encrypted_data:
            raise ValueError("Encrypted data cannot be empty")

        try:
            return self.fernet.decrypt(encrypted_data).decode()
        except InvalidToken:
            raise InvalidToken("Decryption failed: Invalid token or wrong encryption key")
        except Exception as e:
            raise Exception(f"Decryption failed: {e}")

    @staticmethod
    def generate_key() -> str:
        """
        Generate a new Fernet encryption key

        Returns:
            Base64-encoded Fernet key as string

        Note:
            This is a utility method for generating new keys.
            The generated key should be stored securely in environment variables.
        """
        return Fernet.generate_key().decode()


# Global encryption service instance
# This can be imported and used throughout the application
encryption_service = EncryptionService()
