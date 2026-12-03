"""instagram_api/config.py
Configuration loader for the Instagram Graph API integration.

Environment variables required:
- META_APP_ID
- META_APP_SECRET
- INSTAGRAM_ACCESS_TOKEN
- INSTAGRAM_USER_ID   (the Instagram Business/Creator user ID associated with the token)

The variables are loaded lazily via ``os.getenv``. If any required variable is missing,
``MissingConfigError`` is raised with a clear message.
"""

import os
from typing import Literal

class MissingConfigError(RuntimeError):
    pass

def _require(var_name: str) -> str:
    value = os.getenv(var_name)
    if not value:
        raise MissingConfigError(f"Environment variable '{var_name}' is required for Instagram API integration.")
    return value

# Expose configuration values as module‑level constants for easy import.
META_APP_ID: str = _require("META_APP_ID")
META_APP_SECRET: str = _require("META_APP_SECRET")
INSTAGRAM_ACCESS_TOKEN: str = _require("INSTAGRAM_ACCESS_TOKEN")
INSTAGRAM_USER_ID: str = _require("INSTAGRAM_USER_ID")

# The API version to use – default to the latest stable version unless overridden.
API_VERSION: str = os.getenv("INSTAGRAM_API_VERSION", "v17.0")

# Base URLs for the Graph API.
GRAPH_API_BASE = f"https://graph.facebook.com/{API_VERSION}"
INSTAGRAM_GRAPH_BASE = f"https://graph.instagram.com/{API_VERSION}"

# Permission scope derived from the token – we cannot introspect it without a call,
# but we expose a helper constant for documentation purposes.
PERMISSION_SCOPE = os.getenv("INSTAGRAM_PERMISSION_SCOPE", "instagram_basic")
"