"""The app's Content-Security-Policy (frontend/nginx-headers.conf) lets the one script written in index.html run, by its
hash, and no other."""

import base64
import hashlib
import re

from tests.paths import FRONTEND, web_headers


def test_the_pages_own_script_is_the_one_allowed():
    scripts = re.findall(r"<script>(.*?)</script>", (FRONTEND / "index.html").read_text(), re.DOTALL)
    hashes = {f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in scripts}
    policy = web_headers()["Content-Security-Policy"]
    assert set(re.findall(r"'sha256-[^']+'", policy)) == hashes, f"script-src in nginx-headers.conf needs {hashes}"
    assert "unsafe" not in policy


def test_the_app_is_https_only():
    assert web_headers()["Strict-Transport-Security"] == "max-age=31536000"
