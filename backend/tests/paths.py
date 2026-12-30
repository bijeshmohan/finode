"""Where the repository's files are, for the tests that read them (the API's own docs, compose.yaml, the app's files)."""

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
FRONTEND = REPO / "frontend"
SHARED = REPO / "shared"


def web_headers() -> dict[str, str]:
    """The headers nginx puts on the app's own files (frontend/nginx-headers.conf)."""
    conf = (FRONTEND / "nginx-headers.conf").read_text()
    return dict(re.findall(r'^add_header (\S+) "(.*)" always;$', conf, re.MULTILINE))
