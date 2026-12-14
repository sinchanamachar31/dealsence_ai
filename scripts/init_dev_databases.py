"""Create independent development SQLite files from static repository snapshots."""

from argparse import ArgumentParser
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def create_development_databases(source_dir: Path, data_dir: Path) -> None:
    files = {
        "dealsense_sim.db": "dealsense_sim.dev.db",
        "dealsense_core.db": "dealsense_core.dev.db",
    }
    data_dir.mkdir(parents=True, exist_ok=True)
    for source_name, target_name in files.items():
        source = source_dir / source_name
        if not source.is_file():
            raise FileNotFoundError(source)
        if any(Path(f"{source}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
            raise RuntimeError(f"Use an inactive snapshot; SQLite sidecar present for {source}")
        if (data_dir / target_name).exists():
            raise FileExistsError(f"Development file already exists: {data_dir / target_name}")

    with TemporaryDirectory(dir=data_dir) as staging_dir:
        staging = Path(staging_dir)
        for source_name, target_name in files.items():
            source = (source_dir / source_name).resolve().as_uri()
            with (
                closing(sqlite3.connect(f"{source}?mode=ro", uri=True)) as snapshot,
                closing(sqlite3.connect(staging / target_name)) as development,
            ):
                snapshot.backup(development)

        for target_name in files.values():
            # A hard link publishes the complete copy without overwriting an existing file.
            (data_dir / target_name).hardlink_to(staging / target_name)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=root)
    parser.add_argument("--destination", type=Path, default=root / ".local" / "dealsense-data")
    args = parser.parse_args()
    create_development_databases(args.source, args.destination)
