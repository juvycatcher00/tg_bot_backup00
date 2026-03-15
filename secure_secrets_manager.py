#!/usr/bin/env python3
"""
Secure Secrets Management System
Supports AWS Secrets Manager and HashiCorp Vault for production-grade secret storage
"""

import os
import json
import asyncio
from typing import Dict, Any, Optional, Union
from enum import Enum
from datetime import datetime, timedelta
import base64
from abc import ABC, abstractmethod
from logger import get_logger

logger = get_logger("secrets_manager")


class SecretsProvider(Enum):
    """Supported secrets management providers"""
    AWS_SECRETS_MANAGER = "aws"
    HASHICORP_VAULT = "vault"
    LOCAL_ENCRYPTED = "local"  # Fallback for development


class SecretsCacheEntry:
    """Cache entry for secrets with TTL"""

    def __init__(self, value: Any, ttl: int = 300):
        self.value = value
        self.expires_at = datetime.now() + timedelta(seconds=ttl)

    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at


class BaseSecretsProvider(ABC):
    """Base class for secrets providers"""

    @abstractmethod
    async def get_secret(self, secret_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a secret by name"""
        pass

    @abstractmethod
    async def set_secret(self, secret_name: str, secret_value: Dict[str, Any]) -> bool:
        """Store or update a secret"""
        pass

    @abstractmethod
    async def delete_secret(self, secret_name: str) -> bool:
        """Delete a secret"""
        pass

    @abstractmethod
    async def list_secrets(self) -> list:
        """List all available secrets"""
        pass

    @abstractmethod
    async def rotate_secret(self, secret_name: str) -> bool:
        """Rotate a secret"""
        pass


class AWSSecretsManager(BaseSecretsProvider):
    """AWS Secrets Manager provider"""

    def __init__(self, region: str = "us-east-1", profile: str = None):
        self.region = region
        self.profile = profile
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """Initialize AWS Secrets Manager client"""
        try:
            import boto3
            from botocore.exceptions import ClientError

            session_kwargs = {}
            if self.profile:
                session_kwargs['profile_name'] = self.profile

            session = boto3.Session(**session_kwargs)
            self.client = session.client('secretsmanager', region_name=self.region)
            logger.info(f"AWS Secrets Manager client initialized for region {self.region}")
        except ImportError:
            logger.error("boto3 not installed. Run: pip install boto3")
            raise
        except Exception as e:
            logger.error(f"Failed to initialize AWS Secrets Manager: {e}")
            raise

    async def get_secret(self, secret_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve secret from AWS Secrets Manager"""
        try:
            from botocore.exceptions import ClientError

            response = await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.get_secret_value,
                secret_name
            )

            # Parse secret string
            if 'SecretString' in response:
                secret = json.loads(response['SecretString'])
                logger.debug(f"Successfully retrieved secret: {secret_name}")
                return secret
            else:
                # Binary secret
                decoded = base64.b64decode(response['SecretBinary'])
                return json.loads(decoded)

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'ResourceNotFoundException':
                logger.warning(f"Secret not found: {secret_name}")
            elif error_code == 'AccessDeniedException':
                logger.error(f"Access denied to secret: {secret_name}")
            else:
                logger.error(f"Error retrieving secret {secret_name}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting secret {secret_name}: {e}")
            return None

    async def set_secret(self, secret_name: str, secret_value: Dict[str, Any]) -> bool:
        """Store or update secret in AWS Secrets Manager"""
        try:
            from botocore.exceptions import ClientError

            secret_string = json.dumps(secret_value)

            # Try to update existing secret first
            try:
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    self.client.update_secret,
                    secret_name,
                    secret_string
                )
                logger.info(f"Updated secret: {secret_name}")
                return True
            except ClientError as e:
                if e.response['Error']['Code'] == 'ResourceNotFoundException':
                    # Create new secret
                    await asyncio.get_event_loop().run_in_executor(
                        None,
                        self.client.create_secret,
                        secret_name,
                        secret_string
                    )
                    logger.info(f"Created new secret: {secret_name}")
                    return True
                raise

        except Exception as e:
            logger.error(f"Error setting secret {secret_name}: {e}")
            return False

    async def delete_secret(self, secret_name: str) -> bool:
        """Delete secret from AWS Secrets Manager"""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.delete_secret,
                secret_name,
                {'ForceDeleteWithoutRecovery': False}  # Allow recovery
            )
            logger.info(f"Deleted secret: {secret_name}")
            return True
        except Exception as e:
            logger.error(f"Error deleting secret {secret_name}: {e}")
            return False

    async def list_secrets(self) -> list:
        """List all secrets in AWS Secrets Manager"""
        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.list_secrets
            )
            return [secret['Name'] for secret in response.get('SecretList', [])]
        except Exception as e:
            logger.error(f"Error listing secrets: {e}")
            return []

    async def rotate_secret(self, secret_name: str) -> bool:
        """Initiate secret rotation"""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.rotate_secret,
                secret_name,
                {'RotationLambdaARN': os.getenv('ROTATION_LAMBDA_ARN')}
            )
            logger.info(f"Initiated rotation for secret: {secret_name}")
            return True
        except Exception as e:
            logger.error(f"Error rotating secret {secret_name}: {e}")
            return False


class HashiCorpVault(BaseSecretsProvider):
    """HashiCorp Vault provider"""

    def __init__(self, vault_url: str, token: str = None, namespace: str = None):
        self.vault_url = vault_url
        self.token = token or os.getenv('VAULT_TOKEN')
        self.namespace = namespace
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """Initialize HashiCorp Vault client"""
        try:
            import hvac

            self.client = hvac.Client(
                url=self.vault_url,
                token=self.token,
                namespace=self.namespace
            )

            if not self.client.is_authenticated():
                raise Exception("Vault authentication failed")

            logger.info(f"HashiCorp Vault client initialized for {self.vault_url}")
        except ImportError:
            logger.error("hvac not installed. Run: pip install hvac")
            raise
        except Exception as e:
            logger.error(f"Failed to initialize HashiCorp Vault: {e}")
            raise

    async def get_secret(self, secret_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve secret from HashiCorp Vault"""
        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.secrets.kv.v2.read_secret_version,
                path=secret_name
            )

            if response and 'data' in response and 'data' in response['data']:
                logger.debug(f"Successfully retrieved secret: {secret_name}")
                return response['data']['data']
            return None

        except Exception as e:
            logger.error(f"Error retrieving secret {secret_name}: {e}")
            return None

    async def set_secret(self, secret_name: str, secret_value: Dict[str, Any]) -> bool:
        """Store or update secret in HashiCorp Vault"""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.secrets.kv.v2.create_or_update_secret,
                path=secret_name,
                secret=secret_value
            )
            logger.info(f"Stored secret: {secret_name}")
            return True
        except Exception as e:
            logger.error(f"Error setting secret {secret_name}: {e}")
            return False

    async def delete_secret(self, secret_name: str) -> bool:
        """Delete secret from HashiCorp Vault"""
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.secrets.kv.v2.delete_metadata_and_all_versions,
                path=secret_name
            )
            logger.info(f"Deleted secret: {secret_name}")
            return True
        except Exception as e:
            logger.error(f"Error deleting secret {secret_name}: {e}")
            return False

    async def list_secrets(self) -> list:
        """List all secrets in HashiCorp Vault"""
        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                self.client.secrets.kv.v2.list_secrets,
                path=""
            )
            return response.get('data', {}).get('keys', [])
        except Exception as e:
            logger.error(f"Error listing secrets: {e}")
            return []

    async def rotate_secret(self, secret_name: str) -> bool:
        """Rotate a secret in Vault"""
        try:
            # Get current secret
            current = await self.get_secret(secret_name)
            if not current:
                return False

            # Generate new values (example for database credentials)
            import secrets
            import string

            if 'password' in current:
                alphabet = string.ascii_letters + string.digits + string.punctuation
                new_password = ''.join(secrets.choice(alphabet) for _ in range(32))
                current['password'] = new_password
                current['rotated_at'] = datetime.now().isoformat()

                # Store updated secret
                return await self.set_secret(secret_name, current)

            return False

        except Exception as e:
            logger.error(f"Error rotating secret {secret_name}: {e}")
            return False


class LocalEncryptedProvider(BaseSecretsProvider):
    """Local encrypted storage provider (for development)"""

    def __init__(self, storage_path: str = ".secrets"):
        self.storage_path = storage_path
        self.cipher = None
        self._initialize_encryption()
        self._ensure_storage()

    def _initialize_encryption(self):
        """Initialize Fernet encryption"""
        from cryptography.fernet import Fernet

        key_path = f"{self.storage_path}.key"
        if os.path.exists(key_path):
            with open(key_path, 'rb') as f:
                key = f.read()
        else:
            key = Fernet.generate_key()
            os.makedirs(os.path.dirname(key_path) or '.', exist_ok=True)
            with open(key_path, 'wb') as f:
                f.write(key)
            os.chmod(key_path, 0o600)

        self.cipher = Fernet(key)

    def _ensure_storage(self):
        """Ensure storage file exists"""
        if not os.path.exists(self.storage_path):
            self._save_secrets({})

    def _load_secrets(self) -> Dict[str, Any]:
        """Load all secrets from encrypted storage"""
        try:
            with open(self.storage_path, 'rb') as f:
                encrypted = f.read()
            decrypted = self.cipher.decrypt(encrypted)
            return json.loads(decrypted)
        except FileNotFoundError:
            # Expected on first run - return empty dict
            return {}
        except Exception as e:
            # SECURITY FIX #10: Log and raise on decryption failure instead of returning empty dict
            # This prevents silent data loss and potential security issues
            logger.error(f"CRITICAL: Failed to decrypt secrets storage: {e}")
            raise ValueError("Failed to decrypt secrets storage. Check encryption key.") from e

    def _save_secrets(self, secrets: Dict[str, Any]):
        """Save all secrets to encrypted storage"""
        encrypted = self.cipher.encrypt(json.dumps(secrets).encode())
        with open(self.storage_path, 'wb') as f:
            f.write(encrypted)
        os.chmod(self.storage_path, 0o600)

    async def get_secret(self, secret_name: str) -> Optional[Dict[str, Any]]:
        """Get secret from local encrypted storage"""
        secrets = self._load_secrets()
        return secrets.get(secret_name)

    async def set_secret(self, secret_name: str, secret_value: Dict[str, Any]) -> bool:
        """Store secret in local encrypted storage"""
        secrets = self._load_secrets()
        secrets[secret_name] = secret_value
        self._save_secrets(secrets)
        return True

    async def delete_secret(self, secret_name: str) -> bool:
        """Delete secret from local storage"""
        secrets = self._load_secrets()
        if secret_name in secrets:
            del secrets[secret_name]
            self._save_secrets(secrets)
            return True
        return False

    async def list_secrets(self) -> list:
        """List all secret names"""
        secrets = self._load_secrets()
        return list(secrets.keys())

    async def rotate_secret(self, secret_name: str) -> bool:
        """Rotate a secret (regenerate values)"""
        secret = await self.get_secret(secret_name)
        if not secret:
            return False

        import secrets
        import string

        # Example rotation for common secret types
        if 'api_key' in secret:
            secret['api_key'] = secrets.token_urlsafe(32)
        if 'password' in secret:
            alphabet = string.ascii_letters + string.digits + string.punctuation
            secret['password'] = ''.join(secrets.choice(alphabet) for _ in range(32))

        secret['rotated_at'] = datetime.now().isoformat()
        return await self.set_secret(secret_name, secret)


class SecureSecretsManager:
    """Main secrets manager that handles provider selection and caching"""

    def __init__(self, provider: SecretsProvider = SecretsProvider.LOCAL_ENCRYPTED, **kwargs):
        self.provider_type = provider
        self.provider = self._initialize_provider(provider, **kwargs)
        self.cache: Dict[str, SecretsCacheEntry] = {}
        self.cache_ttl = kwargs.get('cache_ttl', 300)  # 5 minutes default

    def _initialize_provider(self, provider: SecretsProvider, **kwargs) -> BaseSecretsProvider:
        """Initialize the appropriate secrets provider"""
        if provider == SecretsProvider.AWS_SECRETS_MANAGER:
            return AWSSecretsManager(
                region=kwargs.get('aws_region', 'us-east-1'),
                profile=kwargs.get('aws_profile')
            )
        elif provider == SecretsProvider.HASHICORP_VAULT:
            return HashiCorpVault(
                vault_url=kwargs.get('vault_url', 'http://localhost:8200'),
                token=kwargs.get('vault_token'),
                namespace=kwargs.get('vault_namespace')
            )
        else:
            return LocalEncryptedProvider(
                storage_path=kwargs.get('storage_path', '.secrets')
            )

    async def get_secret(self, secret_name: str, bypass_cache: bool = False) -> Optional[Dict[str, Any]]:
        """Get secret with caching"""
        # Check cache first
        if not bypass_cache and secret_name in self.cache:
            entry = self.cache[secret_name]
            if not entry.is_expired():
                logger.debug(f"Returning cached secret: {secret_name}")
                return entry.value

        # Fetch from provider
        secret = await self.provider.get_secret(secret_name)

        # Update cache
        if secret is not None:
            self.cache[secret_name] = SecretsCacheEntry(secret, self.cache_ttl)

        return secret

    async def get_bot_credentials(self) -> Dict[str, Any]:
        """Get all bot credentials"""
        return await self.get_secret("telegram-bot/credentials") or {}

    async def get_database_credentials(self) -> Dict[str, Any]:
        """Get database credentials"""
        return await self.get_secret("database/postgresql") or {}

    async def get_redis_credentials(self) -> Dict[str, Any]:
        """Get Redis credentials"""
        return await self.get_secret("cache/redis") or {}

    async def get_payment_credentials(self) -> Dict[str, Any]:
        """Get payment provider credentials"""
        return await self.get_secret("payments/providers") or {}

    async def set_secret(self, secret_name: str, secret_value: Dict[str, Any]) -> bool:
        """Store or update a secret"""
        success = await self.provider.set_secret(secret_name, secret_value)

        # Invalidate cache
        if success and secret_name in self.cache:
            del self.cache[secret_name]

        return success

    async def rotate_all_secrets(self) -> Dict[str, bool]:
        """Rotate all managed secrets"""
        results = {}
        secrets = await self.provider.list_secrets()

        for secret_name in secrets:
            results[secret_name] = await self.provider.rotate_secret(secret_name)

        # Clear cache after rotation
        self.cache.clear()

        return results

    async def migrate_from_env(self):
        """Migrate secrets from .env file to secure storage"""
        from dotenv import load_dotenv
        load_dotenv()

        # Bot credentials
        bot_creds = {
            'token': os.getenv('BOT_TOKEN'),
            'admin_id': os.getenv('SUPER_ADMIN_ID'),
            'payment_token': os.getenv('PAYMENT_PROVIDER_TOKEN')
        }
        await self.set_secret('telegram-bot/credentials', bot_creds)

        # Database credentials
        db_creds = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5432)),
            'database': os.getenv('DB_NAME'),
            'user': os.getenv('DB_USER'),
            'password': os.getenv('DB_PASSWORD')
        }
        await self.set_secret('database/postgresql', db_creds)

        # Redis credentials
        redis_creds = {
            'host': os.getenv('REDIS_HOST', 'localhost'),
            'port': int(os.getenv('REDIS_PORT', 6379)),
            'db': int(os.getenv('REDIS_DB', 0))
        }
        await self.set_secret('cache/redis', redis_creds)

        logger.info("Successfully migrated secrets from .env to secure storage")


# Global instance
_secrets_manager: Optional[SecureSecretsManager] = None


def get_secrets_manager() -> SecureSecretsManager:
    """Get the global secrets manager instance"""
    global _secrets_manager
    if _secrets_manager is None:
        # Determine provider from environment
        provider_name = os.getenv('SECRETS_PROVIDER', 'local').lower()

        if provider_name == 'aws':
            provider = SecretsProvider.AWS_SECRETS_MANAGER
        elif provider_name == 'vault':
            provider = SecretsProvider.HASHICORP_VAULT
        else:
            provider = SecretsProvider.LOCAL_ENCRYPTED

        _secrets_manager = SecureSecretsManager(
            provider=provider,
            aws_region=os.getenv('AWS_REGION', 'us-east-1'),
            vault_url=os.getenv('VAULT_URL', 'http://localhost:8200'),
            vault_token=os.getenv('VAULT_TOKEN'),
            cache_ttl=int(os.getenv('SECRETS_CACHE_TTL', 300))
        )

    return _secrets_manager


async def initialize_secrets():
    """Initialize secrets management system"""
    manager = get_secrets_manager()

    # Check if migration is needed
    if os.path.exists('.env') and not await manager.get_secret('telegram-bot/credentials'):
        logger.info("Migrating secrets from .env file...")
        await manager.migrate_from_env()

    return manager


if __name__ == "__main__":
    # Example usage and migration
    async def main():
        manager = await initialize_secrets()

        # Get credentials
        bot_creds = await manager.get_bot_credentials()
        print(f"Bot credentials loaded: {bool(bot_creds)}")

        # List all secrets (show count only for security)
        secrets = await manager.provider.list_secrets()
        print(f"Available secrets count: {len(secrets) if secrets else 0}")

    asyncio.run(main())