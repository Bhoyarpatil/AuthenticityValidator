"""Ed25519 cryptographic signing and verification for Evidence Passports (C4)."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from app.config import settings
from app.core.logging import logger
from app.models.schemas import EvidencePassport


def _normalize_for_canonical(obj: Any) -> Any:
    """Recursively normalize objects for cross-platform canonical JSON (RFC 8785).

    Converts integer floats (e.g. 100.0) to ints (100) so that JS JSON.stringify
    and Python json.dumps match byte-for-byte. Excludes passport keys.
    """
    if isinstance(obj, dict):
        return {k: _normalize_for_canonical(v) for k, v in obj.items() if k != "passport"}
    elif isinstance(obj, (list, tuple)):
        return [_normalize_for_canonical(x) for x in obj]
    elif isinstance(obj, float) and obj.is_integer():
        return int(obj)
    return obj


def get_canonical_json_bytes(data: dict[str, Any]) -> bytes:
    """Serialize dictionary to canonical JSON representation (sorted keys, compact, UTF-8)."""
    clean_dict = _normalize_for_canonical(data)
    return json.dumps(
        clean_dict,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")


def compute_sha256(data: bytes) -> str:
    """Compute SHA-256 hex digest for binary data."""
    return hashlib.sha256(data).hexdigest()


class PassportSigner:
    """Manages Ed25519 key loading, generation, signing, and verification."""

    def __init__(self) -> None:
        self._private_key: ed25519.Ed25519PrivateKey | None = None
        self._public_key: ed25519.Ed25519PublicKey | None = None
        self._init_keys()

    def _init_keys(self) -> None:
        """Initialize or load Ed25519 signing keypair."""
        # 1. Check if configured in environment
        if settings.PASSPORT_SIGNING_KEY_PATH:
            key_path = Path(settings.PASSPORT_SIGNING_KEY_PATH)
            if key_path.exists():
                try:
                    with open(key_path, "rb") as f:
                        self._private_key = serialization.load_pem_private_key(
                            f.read(), password=None
                        )
                        self._public_key = self._private_key.public_key()
                        logger.info(f"Loaded Ed25519 signing key from {key_path}")
                        return
                except Exception as exc:
                    logger.warning(f"Failed to load configured key {key_path}: {exc}")

        # 2. Check local fallback file
        local_key = settings.BASE_DIR / settings.LOCAL_KEY_PATH
        if local_key.exists():
            try:
                with open(local_key, "rb") as f:
                    self._private_key = serialization.load_pem_private_key(
                        f.read(), password=None
                    )
                    self._public_key = self._private_key.public_key()
                    return
            except Exception as exc:
                logger.warning(f"Could not read local key {local_key}: {exc}")

        # 3. Auto-generate local key if permitted
        if settings.AUTO_GENERATE_LOCAL_KEY:
            try:
                private_key = ed25519.Ed25519PrivateKey.generate()
                pem = private_key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption()
                )
                with open(local_key, "wb") as f:
                    f.write(pem)
                self._private_key = private_key
                self._public_key = private_key.public_key()
                logger.info(f"Generated new Ed25519 signing key at {local_key}")
            except Exception as exc:
                logger.error(f"Failed to auto-generate local signing key: {exc}")
                # Generate ephemeral in-memory key
                self._private_key = ed25519.Ed25519PrivateKey.generate()
                self._public_key = self._private_key.public_key()

    def get_public_key_hex(self) -> str:
        """Return raw public key bytes as hex string."""
        if not self._public_key:
            return ""
        raw_bytes = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw
        )
        return raw_bytes.hex()

    def sign_report(self, doc_sha256: str, report_dict: dict[str, Any]) -> EvidencePassport:
        """Generate an Evidence Passport for a document and its verification report."""
        if not self._private_key:
            raise RuntimeError("Ed25519 private key is not initialized.")

        canonical_report_bytes = get_canonical_json_bytes(report_dict)
        report_sha256 = compute_sha256(canonical_report_bytes)

        # Message to sign: doc_sha256:report_sha256
        message_to_sign = f"{doc_sha256}:{report_sha256}".encode()
        signature = self._private_key.sign(message_to_sign)

        now = datetime.now(UTC)
        return EvidencePassport(
            passport_version="1.0",
            document_sha256=doc_sha256,
            report_sha256=report_sha256,
            signature_ed25519=signature.hex(),
            public_key_hex=self.get_public_key_hex(),
            signed_at=now,
            issuer="AuthenticityValidator-PassportService"
        )

    @staticmethod
    def verify_passport(report_dict: dict[str, Any], passport: EvidencePassport) -> tuple[bool, str]:
        """Verify an Evidence Passport's integrity and signature offline."""
        try:
            # 1. Recalculate canonical report hash
            canonical_bytes = get_canonical_json_bytes(report_dict)
            recalculated_report_sha256 = compute_sha256(canonical_bytes)

            if recalculated_report_sha256 != passport.report_sha256:
                return False, (
                    f"Report hash mismatch! Expected {passport.report_sha256}, "
                    f"computed {recalculated_report_sha256}. Report has been altered."
                )

            # 2. Reconstruct Ed25519 public key
            try:
                public_key_bytes = bytes.fromhex(passport.public_key_hex)
                public_key = ed25519.Ed25519PublicKey.from_public_bytes(public_key_bytes)
            except Exception as e:
                return False, f"Invalid public key encoding: {e}"

            # 3. Verify signature
            try:
                sig_bytes = bytes.fromhex(passport.signature_ed25519)
                message = f"{passport.document_sha256}:{passport.report_sha256}".encode()
                public_key.verify(sig_bytes, message)
            except InvalidSignature:
                return False, "Cryptographic signature verification failed: signature is invalid."
            except Exception as e:
                return False, f"Signature verification error: {e}"

            return True, "Evidence Passport successfully verified. Document and report are authentic and untampered."
        except Exception as exc:
            return False, f"Verification failed with unexpected error: {exc}"


signer = PassportSigner()
