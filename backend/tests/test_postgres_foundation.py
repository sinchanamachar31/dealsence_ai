"""Fast importer and guard checks alongside the separate real-PostgreSQL runner."""
from datetime import datetime, timezone

import pytest

from backend.database.foundation_import import read_sqlite, source_hash, utc
from backend.database.postgres_foundation import target_roles


def test_explicit_timestamp_offset_is_normalized():
    assert utc("2026-12-01T12:00:00+05:30", confirmed_naive_utc=False) == datetime(
        2026, 12, 1, 6, 30, tzinfo=timezone.utc
    )


def test_unconfirmed_naive_timestamp_is_refused():
    with pytest.raises(ValueError, match="lacks confirmed"):
        utc("2026-11-20 12:00:00.000000", confirmed_naive_utc=False)
    assert utc("2026-11-20 12:00:00.000000", confirmed_naive_utc=True).tzinfo == timezone.utc


@pytest.mark.parametrize("name", ["postgres", "dealsense", "template0", "dealsense_core_db", "dealsense_sim_db"])
def test_existing_and_operational_names_are_refused(name):
    with pytest.raises(ValueError, match="outside the approved"):
        target_roles(name)


def test_target_roles_are_namespaced_and_fit_postgresql():
    roles = target_roles("dealsense_ds02f3_test_20261213t164000z_1234abcd")
    assert len(set(roles.values())) == 6
    assert all(len(role) <= 63 and role.endswith("_1234abcd") for role in roles.values())


def test_stale_fingerprints_or_any_sidecars_fail_before_inspection(tmp_path):
    source = tmp_path / "fixture.db"
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="fingerprint"):
        read_sqlite(source, "0" * 64)
    (tmp_path / "fixture.db-wal").write_bytes(b"pending")
    with pytest.raises(ValueError, match="sidecar"):
        source_hash(source)
