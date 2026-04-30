"""
Authentication service for user authentication and JWT token management

Provides password hashing, verification, JWT token generation and validation,
and password reset token management.
"""

import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings


class AuthService:
    """Service for authentication operations including password hashing and JWT tokens"""

    def __init__(
        self,
        secret_key: str | None = None,
        algorithm: str | None = None,
        access_token_expire_minutes: int | None = None,
    ):
        """
        Initialize authentication service

        Args:
            secret_key: Secret key for JWT signing. If None, loads from settings.
            algorithm: JWT algorithm. If None, loads from settings.
            access_token_expire_minutes: Token expiration time. If None, loads from settings.

        Raises:
            ValueError: If secret_key is not provided
        """
        self.secret_key = secret_key or settings.secret_key
        self.algorithm = algorithm or settings.algorithm
        self.access_token_expire_minutes = (
            access_token_expire_minutes or settings.access_token_expire_minutes
        )

        if not self.secret_key:
            raise ValueError("Secret key must be provided")

    def hash_password(self, password: str) -> str:
        """
        Hash a password using bcrypt

        Args:
            password: Plain text password to hash

        Returns:
            Hashed password string

        Raises:
            ValueError: If password is empty or None
        """
        if not password:
            raise ValueError("Password cannot be empty")

        # Hash password using bcrypt
        password_bytes = password.encode("utf-8")
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password_bytes, salt)
        return hashed.decode("utf-8")

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against its hash

        Args:
            plain_password: Plain text password to verify
            hashed_password: Hashed password to compare against

        Returns:
            True if password matches, False otherwise

        Raises:
            ValueError: If either password is empty or None
        """
        if not plain_password:
            raise ValueError("Plain password cannot be empty")
        if not hashed_password:
            raise ValueError("Hashed password cannot be empty")

        # Verify password using bcrypt
        password_bytes = plain_password.encode("utf-8")
        hashed_bytes = hashed_password.encode("utf-8")
        return bcrypt.checkpw(password_bytes, hashed_bytes)

    def create_access_token(self, data: dict, expires_delta: timedelta | None = None) -> str:
        """
        Create a JWT access token

        Args:
            data: Dictionary of claims to encode in the token
            expires_delta: Optional custom expiration time. If None, uses default.

        Returns:
            Encoded JWT token string

        Raises:
            ValueError: If data is empty or None
            Exception: If token encoding fails
        """
        if not data:
            raise ValueError("Token data cannot be empty")

        to_encode = data.copy()

        # Set expiration time
        now = datetime.now(UTC)
        if expires_delta:
            expire = now + expires_delta
        else:
            expire = now + timedelta(minutes=self.access_token_expire_minutes)

        # Add standard claims
        to_encode.update({"exp": expire, "iat": now, "jti": str(uuid.uuid4())})

        try:
            encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
            return encoded_jwt
        except Exception as e:
            raise Exception(f"Token encoding failed: {e}")

    def decode_token(self, token: str) -> dict:
        """
        Decode and validate a JWT token

        Args:
            token: JWT token string to decode

        Returns:
            Dictionary of decoded token claims

        Raises:
            ValueError: If token is empty or None
            JWTError: If token is invalid, expired, or signature verification fails
        """
        if not token:
            raise ValueError("Token cannot be empty")

        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except JWTError as e:
            raise JWTError(f"Token validation failed: {e}")

    def create_reset_token(self, user_id: str, expires_delta: timedelta | None = None) -> str:
        """
        Create a password reset token

        Args:
            user_id: User ID to encode in the token
            expires_delta: Optional custom expiration time. If None, uses 1 hour.

        Returns:
            Encoded JWT reset token string

        Raises:
            ValueError: If user_id is empty or None
            Exception: If token encoding fails
        """
        if not user_id:
            raise ValueError("User ID cannot be empty")

        # Reset tokens expire in 1 hour by default (or 24 hours as per requirements)
        if expires_delta is None:
            expires_delta = timedelta(hours=24)

        data = {"sub": user_id, "type": "password_reset"}
        return self.create_access_token(data, expires_delta)

    def verify_reset_token(self, token: str) -> str | None:
        """
        Verify a password reset token and extract user ID

        Args:
            token: JWT reset token string to verify

        Returns:
            User ID if token is valid, None otherwise

        Raises:
            ValueError: If token is empty or None
            JWTError: If token is invalid or expired
        """
        if not token:
            raise ValueError("Token cannot be empty")

        try:
            payload = self.decode_token(token)

            # Verify token type
            if payload.get("type") != "password_reset":
                raise JWTError("Invalid token type")

            user_id = payload.get("sub")
            if not user_id:
                raise JWTError("Token missing user ID")

            return user_id
        except JWTError as e:
            raise JWTError(f"Reset token validation failed: {e}")


# Global auth service instance
# This can be imported and used throughout the application
auth_service = AuthService()
