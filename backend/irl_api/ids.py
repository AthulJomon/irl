"""Public ids.

The database keeps uuids (as the spec's schema says). The API shows them as a type prefix plus
the 26 character ULID spelling of the same 128 bits, e.g. ``evt_01JFZ...``, matching the
contract's examples. New uuids are generated with a millisecond timestamp first, so ids sort by
creation time.
"""

import os
import time
import uuid

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_DECODE = {c: i for i, c in enumerate(_ALPHABET)}

PREFIX = {"event": "evt", "venue": "ven", "user": "usr"}


def new_uuid() -> uuid.UUID:
    ms = int(time.time() * 1000) & ((1 << 48) - 1)
    rand = int.from_bytes(os.urandom(10), "big")
    return uuid.UUID(int=(ms << 80) | rand)


def encode(kind: str, value: uuid.UUID) -> str:
    n = value.int
    chars = []
    for _ in range(26):
        chars.append(_ALPHABET[n & 31])
        n >>= 5
    return f"{PREFIX[kind]}_{''.join(reversed(chars))}"


def decode(kind: str, public_id: str) -> uuid.UUID | None:
    """Return the uuid for a public id, or None if it is not a valid id of that kind."""
    prefix = PREFIX[kind] + "_"
    if not public_id.startswith(prefix):
        return None
    body = public_id[len(prefix) :].upper()
    if len(body) != 26 or body[0] not in "01234567":
        return None
    n = 0
    for c in body:
        if c not in _DECODE:
            return None
        n = (n << 5) | _DECODE[c]
    return uuid.UUID(int=n)
