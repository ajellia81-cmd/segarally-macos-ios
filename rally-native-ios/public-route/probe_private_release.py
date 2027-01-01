"""One-use synthetic GitHub draft probe. No game input or output."""
import hashlib
import json
import os
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

REPO = "ajellia81-cmd/segarally-native-ios-private-build"
BASE = f"https://api.github.com/repos/{REPO}"
PAYLOAD = b"Sega Rally Native synthetic private transport receipt\n"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, *, method="GET", token=None, data=None, mime=None,
            accept="application/vnd.github+json", error_headers=None):
    parts = urlsplit(url)
    allowed = {"api.github.com", "uploads.github.com"}
    if not token:
        allowed.update(("github.com", "release-assets.githubusercontent.com"))
    if parts.scheme != "https" or parts.netloc not in allowed or parts.fragment:
        raise RuntimeError("Unexpected transport host")
    headers = {"Accept": accept, "User-Agent": "Sega-Rally-Native-route-probe"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if mime:
        headers["Content-Type"] = mime
    req = Request(url, data=data, method=method, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=25) as reply:
            return reply.status, reply.read(1024 * 1024 + 1), None
    except HTTPError as exc:
        with exc:
            if error_headers is not None:
                for name in ("Retry-After", "X-RateLimit-Remaining", "X-RateLimit-Reset"):
                    value = exc.headers.get(name)
                    if value is not None:
                        error_headers[name] = value
            return exc.code, b"", exc.headers.get("Location")


def main():
    token = os.environ["RALLY_PRIVATE_DELIVERY_TOKEN"]
    if os.environ.get("GITHUB_REPOSITORY") != "ajellia81-cmd/segarally-macos-ios":
        raise RuntimeError("Wrong public workflow repository")
    if any(os.environ.get(k) != "ajellia81-cmd"
           for k in ("GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR")):
        raise RuntimeError("Owner invocation required")

    def json_call(url, *, method="GET", body=None, expected=200):
        status, data, _ = request(url, method=method, token=token,
                                  data=json.dumps(body).encode() if body is not None else None,
                                  mime="application/json" if body is not None else None)
        if status != expected:
            raise RuntimeError(f"Unexpected API response ({status})")
        return json.loads(data) if data else None

    def anonymous_denied(url, accept="application/vnd.github+json"):
        status, _, redirect = request(url, accept=accept)
        if status not in (401, 403, 404) or redirect:
            raise RuntimeError("Anonymous access denial was not confirmed")

    repo = json_call(BASE)
    if repo.get("full_name") != REPO or repo.get("private") is not True or repo.get("visibility") != "private":
        raise RuntimeError("Dedicated delivery repository is not private")
    anonymous_denied(BASE)
    tag = "rally-synthetic-route-" + uuid4().hex
    rel = json_call(BASE + "/releases", method="POST",
                    body={"tag_name": tag, "name": "Synthetic route verification", "draft": True},
                    expected=201)
    rid = rel.get("id")
    if type(rid) is not int or rid <= 0:
        raise RuntimeError("Unexpected draft ID")
    draft = f"{BASE}/releases/{rid}"
    asset_url = None
    try:
        if rel.get("draft") is not True or rel.get("tag_name") != tag:
            raise RuntimeError("Created release is not the requested draft")
        anonymous_denied(draft)
        upload = f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets"
        if rel.get("upload_url") != upload + "{?name,label}":
            raise RuntimeError("Unexpected upload endpoint")
        status, data, _ = request(upload + "?name=synthetic-input.txt", method="POST",
                                  token=token, data=PAYLOAD, mime="text/plain")
        if status != 201:
            raise RuntimeError(f"Synthetic upload failed ({status})")
        asset = json.loads(data)
        aid = asset.get("id")
        if type(aid) is not int or aid <= 0:
            raise RuntimeError("Unexpected asset ID")
        asset_url = f"{BASE}/releases/assets/{aid}"
        accept = "application/octet-stream"
        anonymous_denied(asset_url, accept)
        status, result, redirect = request(asset_url, token=token, accept=accept)
        if status in (301, 302, 303, 307, 308):
            location = urlsplit(redirect or "")
            if location.scheme != "https" or location.netloc != "release-assets.githubusercontent.com":
                raise RuntimeError("Unexpected authenticated download redirect")
            status, result, _ = request(redirect, accept=accept)
        if status != 200 or len(result) != len(PAYLOAD) or hashlib.sha256(result).digest() != hashlib.sha256(PAYLOAD).digest():
            raise RuntimeError("Synthetic receipt verification failed")
        if json_call(draft).get("draft") is not True:
            raise RuntimeError("Release is no longer a draft")
    finally:
        # Asset first: deleting a release alone should not be relied on for
        # cleanup. Attempt release deletion even if asset deletion fails.
        try:
            if asset_url:
                json_call(asset_url, method="DELETE", expected=204)
        finally:
            json_call(draft, method="DELETE", expected=204)
        for url in (asset_url, draft):
            if url and request(url, token=token)[0] not in (404, 410):
                raise RuntimeError("Synthetic cleanup could not be verified")
    print("Private draft round trip: authenticated write/read, anonymous denial, checksum and cleanup passed.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Do not print endpoint details, response bodies or signed URL traces.
        sys.exit("Private draft probe stopped; review owner access or draft cleanup directly in the private repository.")
