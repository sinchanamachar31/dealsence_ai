"""Database-independent versioned media mapping for DS-02D-Lite assets."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.core.config import settings

MEDIA_MANIFEST_PATH = Path(__file__).resolve().with_name("creator_media_ds02d.json")


def _static_asset_exists(url_path: Optional[str]) -> bool:
    if not isinstance(url_path, str) or not url_path.startswith("/static/"):
        return False
    rel = url_path[len("/static/"):].lstrip("/")
    if not rel:
        return False
    static_root = settings.static_dir.resolve()
    candidate = (static_root / rel).resolve()
    return candidate.is_relative_to(static_root) and candidate.is_file()


@lru_cache(maxsize=1)
def _load_media_registry() -> Dict[str, Any]:
    if not MEDIA_MANIFEST_PATH.is_file():
        return {"creator_avatars": {}, "content_overrides": {}}
    return json.loads(MEDIA_MANIFEST_PATH.read_text(encoding="utf-8"))


def resolve_creator_avatar_url(
    creator_id: Optional[int],
    stored_avatar_url: Optional[str] = None,
    *,
    is_active: bool = True,
) -> Optional[str]:
    """Return the versioned avatar path for an active creator if present on disk."""
    if not is_active or creator_id is None:
        return None
    entry = _load_media_registry().get("creator_avatars", {}).get(str(creator_id))
    if isinstance(entry, dict):
        mapped = entry.get("avatar_url")
        if _static_asset_exists(mapped):
            return mapped
    return stored_avatar_url


def resolve_content_media_paths(
    content_id: Optional[int],
    stored_thumbnail_path: Optional[str],
    stored_video_path: Optional[str] = None,
    *,
    is_active: bool = True,
) -> Tuple[Optional[str], Optional[str]]:
    """Return versioned thumbnail/video paths for a content item without mutating DB rows."""
    if not is_active or content_id is None:
        return stored_thumbnail_path, stored_video_path
    entry = _load_media_registry().get("content_overrides", {}).get(str(content_id))
    if not isinstance(entry, dict):
        return stored_thumbnail_path, stored_video_path
    thumb = entry.get("thumbnail_path")
    resolved_thumb = thumb if _static_asset_exists(thumb) else stored_thumbnail_path
    video = entry.get("video_path")
    resolved_video = video if (video and _static_asset_exists(video)) else stored_video_path
    return resolved_thumb, resolved_video
