"""Package-root-aware path resolution utilities for DealSense AI.

Resolves default dataset and model artifact paths relative to `dealsense/`
regardless of the current working directory, while preserving explicit custom
paths, environment variable overrides, and missing-file sentinel checks.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional, Union

DEALSENSE_ROOT: Path = Path(__file__).resolve().parents[1]


def resolve_dealsense_path(
    raw_path: Optional[Union[str, os.PathLike[str]]] = None,
    *,
    default_relative: Optional[str] = None,
    env_var: Optional[str] = None,
    must_exist: bool = False,
) -> str:
    """Resolve a DealSense dataset, artifact, or cache path reliably across CWDs.

    Resolution priority:
    1. Explicit `raw_path` (when not None/empty), falling back to `env_var` then `default_relative`.
    2. Absolute paths are returned normalized as-is.
    3. Existing relative paths against the current working directory are preserved.
    4. Existing relative paths under `DEALSENSE_ROOT` (or paths rooted at `ai_engine/`)
       resolve cleanly against `DEALSENSE_ROOT` without hardcoding machine paths.
    """
    candidate_raw: Optional[str]
    if raw_path is not None and str(raw_path).strip():
        candidate_raw = os.fspath(raw_path).strip()
    elif env_var and os.getenv(env_var, "").strip():
        candidate_raw = os.getenv(env_var, "").strip()
    elif default_relative:
        candidate_raw = default_relative
    else:
        raise ValueError("A path, environment override, or default_relative path is required.")

    path_obj = Path(candidate_raw)
    if path_obj.is_absolute():
        resolved = str(path_obj)
    elif path_obj.exists():
        resolved = str(path_obj.resolve())
    else:
        root_candidate = DEALSENSE_ROOT / path_obj
        is_default_layout = bool(path_obj.parts) and path_obj.parts[0] == "ai_engine"
        if root_candidate.exists() or is_default_layout or raw_path is None:
            resolved = str(root_candidate.resolve())
        else:
            # Keep unknown/sentinel relative names intact (e.g. test missing-file guards)
            resolved = candidate_raw

    if must_exist and not os.path.exists(resolved):
        raise FileNotFoundError(
            f"DealSense resource not found at '{resolved}' "
            f"(input='{candidate_raw}', cwd='{os.getcwd()}', root='{DEALSENSE_ROOT}')."
        )
    return resolved
