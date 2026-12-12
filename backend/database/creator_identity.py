"""Versioned approved public identities. DS-02B retains legacy provenance."""

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from backend.database.creator_roster import HANDLE_PATTERN, reviewed_roster

VERSION = "DS-02B.1C"
APPROVED_MAPPING_SHA256 = "7e0c74b64cb4f02e632e88f2882213e117d23c998974f7a6690455f146dd71e5"
FLAGSHIPS = {
    2: (1, "Kiara Sethi", "@kiara.in.daylight"),
    4: (2, "Vihaan Kapoor", "@vihaan.oneport"),
    1: (3, "Maya Narayanan", "@mayaspoonful"),
    5: (4, "Ishani Hegde", "@ishani.keeps"),
    3: (5, "Reyansh Malhotra", "@rey.roomtorep"),
}
MANIFEST = Path(__file__).with_name("creator_identity_ds02b1c.json")


@dataclass(frozen=True)
class Identity:
    creator_id: int
    previous_bio_sha256: str
    display_name: str
    handle: str
    bio: str

    def claims(self, past):
        yield (self.handle[1:], self.creator_id, True, VERSION)
        yield (past.new_username[1:], self.creator_id, False, "DS-02B")
        if past.previous_handle:
            yield (past.previous_handle[1:], self.creator_id, False, "original-seed")


def text_sha256(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest() if isinstance(value, str) else None


@lru_cache(maxsize=1)
def approved_identities():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if (manifest["version"], manifest["baseline"], manifest["approved_mapping_sha256"]) != (
        VERSION, "DS-02B", APPROVED_MAPPING_SHA256
    ):
        raise ValueError("Unexpected identity manifest provenance")
    ids = [Identity(**row) for row in manifest["creators"]]
    past = {row.creator_id: row for row in reviewed_roster()}
    if len(ids) != 120 or {row.creator_id for row in ids} != set(past):
        raise ValueError("Approved identity IDs do not match DS-02B")
    claims = [key for row in ids for key, _, _, _ in row.claims(past[row.creator_id])]
    if (len(claims) != 355 or len(set(claims)) != len(claims)
            or any(not HANDLE_PATTERN.fullmatch("@" + key) for key in claims)
            or any(not HANDLE_PATTERN.fullmatch(row.handle) for row in ids)):
        raise ValueError("Invalid or colliding approved usernames")
    if (len({row.display_name.casefold() for row in ids}) != 120
            or any(not row.display_name.strip() or not row.bio.strip() or len(row.bio) > 150 for row in ids)):
        raise ValueError("Invalid approved display names or biographies")
    demos = {row.creator_id: (past[row.creator_id].spotlight_order, row.display_name, row.handle)
             for row in ids if past[row.creator_id].is_demo}
    if demos != FLAGSHIPS:
        raise ValueError("Unexpected flagship identity or spotlight order")
    return {row.creator_id: row for row in ids}


def manifest_sha256():
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
