"""Reviewed DS-02B roster and shared creator visibility schema."""

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


ROSTER_COLUMNS = {
    "is_active": "BOOLEAN NOT NULL DEFAULT TRUE",
    "spotlight_order": "INTEGER",
    "previous_handle": "VARCHAR",
}

HANDLE_PATTERN = re.compile(r"@[a-z0-9._]{1,30}", re.ASCII)


@dataclass(frozen=True)
class RosterEntry:
    creator_id: int
    full_name: str
    old_username: str
    new_username: str
    niche: str
    is_active: bool
    is_demo: bool
    spotlight_order: int | None

    @property
    def previous_handle(self) -> str | None:
        return self.old_username if self.old_username != self.new_username else None


@lru_cache(maxsize=1)
def reviewed_roster() -> tuple[RosterEntry, ...]:
    path = Path(__file__).with_name("creator_roster_ds02b.csv")
    with path.open(encoding="utf-8", newline="") as source:
        return tuple(
            RosterEntry(
                int(row["creator_id"]), row["full_name"], row["old_username"],
                row["new_username"], row["niche"], row["is_active"] == "1",
                row["is_demo"] == "1", int(row["spotlight_order"]) if row["spotlight_order"] else None,
            )
            for row in csv.DictReader(source)
        )


@lru_cache(maxsize=1)
def roster_by_seed_handle() -> dict[str, RosterEntry]:
    return {row.old_username: row for row in reviewed_roster()}
