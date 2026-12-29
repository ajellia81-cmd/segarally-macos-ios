"""Owner-scoped Sega Rally draft input and output on a public hosted runner."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from probe_private_release import BASE, REPO, request

INPUT_NAME = "srallycb-build.zip"
INPUT_SIZE = 17066526
INPUT_DRAFT_ID = "503185276"
INPUT_CANONICAL_TAG = "untagged-e04af8761a8f3321a419"
INPUT_SHA = "9e51918d6edf053b517e07e37cb88e2cfe589c32a826f56eb9ebb0a5e25d7ec0"
IPA_NAME = "SegaRallyNative-unsigned.ipa"
MAX_IPA = 128 * 1024**2


def strict_denial(reply):
    status, _, location = reply
    if status != 404 or location:
        raise RuntimeError("Anonymous request did not return an unredirected 404")


def json_call(url, token, *, method="GET", value=None, expect=200):
    status, body, _ = request(url, method=method, token=token,
                              data=None if value is None else json.dumps(value).encode(),
                              mime=None if value is None else "application/json")
    if status != expect:
        raise RuntimeError(f"Repository API response {status}")
    return json.loads(body) if body else None


def read_asset(url, token, max_bytes):
    import urllib.request
    from probe_private_release import NoRedirect
    from urllib.error import HTTPError
    accept = "application/octet-stream"
    strict_denial(request(url, accept=accept))
    opener = urllib.request.build_opener(NoRedirect())
    try:
        response = opener.open(urllib.request.Request(url, headers={
            "Accept": accept, "Authorization": "Bearer " + token,
            "User-Agent": "Sega-Rally-Native",
        }), timeout=45)
    except HTTPError as exc:
        with exc:
            location = exc.headers.get("Location", "")
            parts = urlsplit(location)
            if exc.code not in (302, 307) or parts.scheme != "https" or parts.netloc != "release-assets.githubusercontent.com" or parts.fragment:
                raise RuntimeError(f"Unexpected authenticated asset response {exc.code}") from None
        # The signed object URL is never logged and receives no credential.
        response = opener.open(location, timeout=45)
    with response:
        data = response.read(max_bytes + 1)
        if response.status != 200 or len(data) > max_bytes:
            raise RuntimeError("Asset exceeds its approved response limit")
        return data


def private_repo(token):
    identity = json_call(BASE, token)
    if (identity.get("full_name") != REPO or identity.get("private") is not True
            or identity.get("visibility") != "private" or identity.get("owner", {}).get("login") != "ajellia81-cmd"):
        raise RuntimeError("Unexpected private repository")
    strict_denial(request(BASE))


def asset_url(asset):
    aid = asset.get("id")
    if type(aid) is not int or aid <= 0:
        raise RuntimeError("Invalid asset identity")
    return f"{BASE}/releases/assets/{aid}"


def check_draft(metadata, release_id, tag, canonical=None):
    prefix = f"https://github.com/{REPO}/releases/tag/"
    html = metadata.get("html_url", "")
    if (metadata.get("id") != int(release_id) or metadata.get("draft") is not True
            or metadata.get("tag_name") != tag or not isinstance(html, str)
            or metadata.get("author", {}).get("login") != "ajellia81-cmd"
            or not html.startswith(prefix)):
        raise RuntimeError("Unexpected draft identity")
    slug = html[len(prefix):]
    if not re.fullmatch(r"untagged-[0-9a-f]{20}", slug) or (canonical is not None and slug != canonical):
        raise RuntimeError("Unexpected canonical draft path")
    strict_denial(request(html))
    return slug


def browser_asset(asset, slug, name):
    expected = f"https://github.com/{REPO}/releases/download/{slug}/{name}"
    if asset.get("browser_download_url") != expected:
        raise RuntimeError("Unexpected canonical asset path")
    strict_denial(request(expected))


def input_draft(token, release_id):
    if release_id != INPUT_DRAFT_ID:
        raise RuntimeError("Input ID differs from the authorized draft")
    url = f"{BASE}/releases/{release_id}"
    metadata = json_call(url, token)
    strict_denial(request(url))
    slug = check_draft(metadata, release_id, "rally-native-input", INPUT_CANONICAL_TAG)
    assets = metadata.get("assets", [])
    if (len(assets) != 1 or assets[0].get("name") != INPUT_NAME
            or assets[0].get("size") != INPUT_SIZE
            or assets[0].get("digest") != "sha256:" + INPUT_SHA
            or assets[0].get("state") != "uploaded"
            or assets[0].get("uploader", {}).get("login") != "ajellia81-cmd"):
        raise RuntimeError("Expected exactly one approved Revision B input in its draft")
    browser_asset(assets[0], slug, INPUT_NAME)
    return asset_url(assets[0])


def main():
    token = os.environ["RALLY_PRIVATE_DELIVERY_TOKEN"]
    if os.environ.get("GITHUB_REPOSITORY") != "ajellia81-cmd/segarally-macos-ios":
        raise RuntimeError("Wrong workflow repository")
    if any(os.environ.get(var) != "ajellia81-cmd" for var in ("GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR")):
        raise RuntimeError("Owner invocation required")
    private_repo(token)
    phase, release_id, file = sys.argv[1:]
    path = Path(file)
    if phase == "fetch":
        url = input_draft(token, release_id)
        data = read_asset(url, token, INPUT_SIZE)
        if len(data) != INPUT_SIZE or hashlib.sha256(data).hexdigest() != INPUT_SHA:
            raise RuntimeError("Revision B archive identity mismatch")
        with path.open("xb") as output:
            output.write(data)
        print("One authorized Revision B input verified.")
    elif phase == "deliver":
        input_url = input_draft(token, release_id)
        if path.name != IPA_NAME or not 0 < path.stat().st_size <= MAX_IPA:
            raise RuntimeError("Unexpected IPA output")
        data = path.read_bytes()
        tag = f"rally-native-owner-{os.environ['GITHUB_RUN_ID']}"
        if not re.fullmatch(r"rally-native-owner-[0-9]+", tag):
            raise RuntimeError("Invalid run identity")
        result = json_call(BASE + "/releases", token, method="POST",
                           value={"tag_name": tag, "name": "Sega Rally Native private IPA", "draft": True},
                           expect=201)
        rid = result.get("id")
        if type(rid) is not int or rid <= 0:
            raise RuntimeError("Unexpected result draft")
        draft = BASE + f"/releases/{rid}"
        output_url = None
        delivered = False
        try:
            strict_denial(request(draft))
            upload = f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets"
            slug = check_draft(result, rid, tag)
            if result.get("upload_url") != upload + "{?name,label}":
                raise RuntimeError("Invalid result upload route")
            status, returned, _ = request(upload + "?name=" + IPA_NAME, method="POST", token=token,
                                          data=data, mime="application/octet-stream")
            if status != 201:
                raise RuntimeError(f"Result upload response {status}")
            asset = json.loads(returned)
            output_url = asset_url(asset)
            digest = hashlib.sha256(data).hexdigest()
            if (asset.get("name") != IPA_NAME or asset.get("size") != len(data)
                    or asset.get("digest") != "sha256:" + digest or asset.get("state") != "uploaded"):
                raise RuntimeError("Unexpected result asset metadata")
            browser_asset(asset, slug, IPA_NAME)
            received = read_asset(output_url, token, MAX_IPA)
            final = json_call(draft, token)
            check_draft(final, rid, tag, slug)
            final_assets = final.get("assets", [])
            if (len(received) != len(data) or hashlib.sha256(received).hexdigest() != digest
                    or len(final_assets) != 1 or asset_url(final_assets[0]) != output_url
                    or final_assets[0].get("digest") != "sha256:" + digest):
                raise RuntimeError("Private result verification failed")
            delivered = True
            json_call(input_url, token, method="DELETE", expect=204)
            if request(input_url, token=token)[0] not in (404, 410):
                raise RuntimeError("Input deletion could not be verified")
            print("Private IPA receipt verified. Single-use input removed.")
        finally:
            if not delivered:
                try:
                    if output_url:
                        json_call(output_url, token, method="DELETE", expect=204)
                finally:
                    json_call(draft, token, method="DELETE", expect=204)
    else:
        raise RuntimeError("Unsupported operation")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except Exception:
        sys.exit("Private transfer stopped. Check the dedicated input or output draft in the owner account.")
