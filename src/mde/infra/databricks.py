"""Databricks workspace identity (SCIM) for the forwarded user token."""

import hashlib
import os
import time

GROUP_TTL_SECONDS = 60
_group_cache: dict[str, tuple[float, list[str]]] = {}


def user_groups(token: str) -> list[str]:
    """Databricks groups of the token's user, cached briefly to avoid a lookup on every callback."""
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.monotonic()
    hit = _group_cache.get(key)
    if hit and now - hit[0] < GROUP_TTL_SECONDS:
        return hit[1]
    from databricks.sdk import WorkspaceClient

    me = WorkspaceClient(host=os.environ["DATABRICKS_HOST"], token=token, auth_type="pat").current_user.me()
    groups = [g.display for g in me.groups or [] if g.display]
    for k in [k for k, (t, _) in _group_cache.items() if now - t >= GROUP_TTL_SECONDS]:
        del _group_cache[k]
    _group_cache[key] = (now, groups)
    return groups
