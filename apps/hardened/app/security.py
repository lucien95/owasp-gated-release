"""Password hashing. HARDENED (fixes F01, A04:2025 Cryptographic Failures).

Argon2id: the first choice in OWASP's Password Storage Cheat Sheet. It is
deliberately slow and memory-hungry, so cracking a stolen hash costs an attacker
real time and memory per guess, and every hash carries its own random salt, so
two users with the same password get different hashes.

Vulnerable version: unsalted MD5, cracked in 0.3 seconds in Chapter 1.
"""

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

# Library defaults (Argon2id, RFC 9106 low-memory profile). Tune for production hardware.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except VerificationError:
        return False
