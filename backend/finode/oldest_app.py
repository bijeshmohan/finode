"""Which builds of the phone apps may still sync with this server.

An app too old for it is refused at `/api/sync` alone, with 426 and `code: app-too-old`: its books are on the phone and go
on working there, and what is done meanwhile is sent once it has been updated.
"""

import re

from fastapi import HTTPException, Request

from .config import settings
from .observability.requests import CLIENT_HEADER

_BUILD = re.compile(r"(ios|android)/[^()]*\((\d{1,9})\)", re.ASCII)


def refuse_old_apps(request: Request) -> None:
    """Whoever does not say which app it is (a script) is let through."""
    said = _BUILD.fullmatch(request.headers.get(CLIENT_HEADER, ""))
    if said is None:
        return
    oldest, url = {
        "ios": (settings.oldest_ios_build, settings.ios_update_url),
        "android": (settings.oldest_android_build, settings.android_update_url),
    }[said[1]]
    if int(said[2]) < oldest:
        raise HTTPException(
            status_code=426,
            detail={"message": "Update finode to go on syncing.", "code": "app-too-old", "update_url": url or None},
        )
