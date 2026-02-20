"""
Device identity management for term-relay.
Manages Ed25519 keypairs and device authentication.
"""

import os
import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.backends import default_backend
import base64
import socket


class DeviceIdentity:
    """Manages device identity with Ed25519 keypair."""

    def __init__(self, config_dir: str, hub_url: str):
        self.config_dir = Path(config_dir).expanduser()
        self.hub_origin = self._normalize_hub_origin(hub_url)
        self.hub_dir = self.config_dir / self._hub_dir_name(self.hub_origin)

        self.id: str = ""
        self.name: str = ""
        self.public_key: str = ""
        self._private_key: Optional[ed25519.Ed25519PrivateKey] = None
        self.tokens: Dict[str, str] = {}

    def _normalize_hub_origin(self, url: str) -> str:
        """Normalize hub URL to origin (scheme://host:port)."""
        from urllib.parse import urlparse
        parsed = urlparse(url)
        port = parsed.port
        if port is None:
            port = 443 if parsed.scheme == "https" else 80
        return f"{parsed.scheme}://{parsed.hostname}:{port}"

    def _hub_dir_name(self, origin: str) -> str:
        """Create safe directory name from hub origin."""
        return origin.replace("://", "_").replace(":", "_").replace("/", "")

    def load_or_create(self) -> bool:
        """Load existing identity or create new one."""
        self.hub_dir.mkdir(parents=True, exist_ok=True)

        identity_file = self.hub_dir / "device.json"
        key_file = self.hub_dir / "device.key"

        if identity_file.exists() and key_file.exists():
            return self._load(identity_file, key_file)
        else:
            return self._create(identity_file, key_file)

    def _load(self, identity_file: Path, key_file: Path) -> bool:
        """Load existing identity."""
        try:
            with open(identity_file) as f:
                data = json.load(f)

            self.id = data["id"]
            self.name = data["name"]
            self.public_key = data["public_key"]
            self.tokens = data.get("tokens", {})

            with open(key_file, "rb") as f:
                self._private_key = serialization.load_pem_private_key(
                    f.read(), password=None, backend=default_backend()
                )

            return True
        except Exception as e:
            print(f"Failed to load identity: {e}")
            return False

    def _create(self, identity_file: Path, key_file: Path) -> bool:
        """Create new identity."""
        try:
            # Generate Ed25519 keypair
            self._private_key = ed25519.Ed25519PrivateKey.generate()
            public_key = self._private_key.public_key()

            # Encode public key as base64
            public_key_bytes = public_key.public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw
            )
            self.public_key = base64.b64encode(public_key_bytes).decode()

            # Generate device ID from public key hash
            hash_bytes = hashlib.sha256(public_key_bytes).digest()
            self.id = base64.urlsafe_b64encode(hash_bytes[:12]).decode().rstrip("=")

            # Device name defaults to hostname
            self.name = socket.gethostname()

            # Save private key
            key_pem = self._private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()
            )
            with open(key_file, "wb") as f:
                f.write(key_pem)
            key_file.chmod(0o600)

            # Save identity
            self.save()

            return True
        except Exception as e:
            print(f"Failed to create identity: {e}")
            return False

    def save(self):
        """Save identity to disk."""
        identity_file = self.hub_dir / "device.json"
        data = {
            "id": self.id,
            "name": self.name,
            "public_key": self.public_key,
            "tokens": self.tokens
        }
        with open(identity_file, "w") as f:
            json.dump(data, f, indent=2)

    def sign(self, message: bytes) -> bytes:
        """Sign message with private key."""
        if self._private_key is None:
            raise ValueError("No private key loaded")
        return self._private_key.sign(message)

    def get_token(self) -> Optional[str]:
        """Get cached token for current hub."""
        return self.tokens.get(self.hub_origin)

    def set_token(self, token: str):
        """Store token for current hub."""
        self.tokens[self.hub_origin] = token
        self.save()
