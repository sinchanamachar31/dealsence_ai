# fix_missing_fields.py
"""DEPRECATED legacy helper.

Previously injected `"collaboration_price": 0` into `unified_influencers.json`
because of a stale field-name mismatch with `estimated_collaboration_price`.
Use `scripts/correct_dataset.py` instead; this script intentionally performs no
zero-price writes.
"""


def main() -> None:
    print(
        "fix_missing_fields.py is deprecated to prevent injecting collaboration_price=0. "
        "Run scripts/correct_dataset.py instead."
    )


if __name__ == "__main__":
    main()
