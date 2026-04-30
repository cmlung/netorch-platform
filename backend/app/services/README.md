# Services Layer

This directory contains all business logic and service-layer
implementations.

## EncryptionService

A service for encrypting and decrypting sensitive data using Fernet
symmetric encryption.

### Usage

```python
from app.services import encryption_service

# Encrypt
plaintext = "my-secret-password"
encrypted = encryption_service.encrypt(plaintext)

# Decrypt
decrypted = encryption_service.decrypt(encrypted)

# Generate a new encryption key
new_key = EncryptionService.generate_key()
```

### Environment Variable

Set `ENCRYPTION_KEY` in your `.env` file:

```env
ENCRYPTION_KEY=your-base64-encoded-fernet-key
```

You can generate a new key with:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Encrypted Columns

The following database columns are encrypted via this service:

- `Credential.encrypted_password`
- `Credential.encrypted_ssh_key`
- `Credential.encrypted_api_token`
- `APIKey.encrypted_key_value`

### Error Handling

- `ValueError`: raised on empty input or an invalid encryption key.
- `InvalidToken`: raised when decryption fails (bad token or wrong key).
