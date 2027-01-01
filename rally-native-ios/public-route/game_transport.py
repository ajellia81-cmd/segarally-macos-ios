"""Owner-scoped Sega Rally draft input and output on a public hosted runner."""
import hashlib
import json
import os
import re
import sys
import time
from contextlib import contextmanager
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from probe_private_release import BASE, REPO, request

INPUT_NAME = "srallycb-build.zip"
INPUT_SIZE = 17066526
INPUT_DRAFT_ID = "503185276"
INPUT_CANONICAL_TAG = "untagged-2df7fd89160f92e12af0"
INPUT_SHA = "9e51918d6edf053b517e07e37cb88e2cfe589c32a826f56eb9ebb0a5e25d7ec0"
IPA_NAME = "SegaRallyNative-unsigned.ipa"
MAX_IPA = 128 * 1024**2


class RouteFailure(RuntimeError):
    def __init__(self, category, status=None, stage=None):
        self.category, self.status, self.stage = category, status, stage

    def diagnostic(self):
        return f"{self.stage}: {self.category}" + (f" (HTTP {self.status})" if self.status else "")


def http_failure(status, category):
    return RouteFailure(category, status)


@contextmanager
def stage(name):
    try:
        yield
    except RouteFailure as error:
        if error.stage is None:
            error.stage = name
        raise
    except HTTPError as error:
        raise RouteFailure("unexpected HTTP response", error.code, name) from None
    except (TimeoutError, URLError, HTTPException, ConnectionError) as error:
        reason = getattr(error, "reason", error)
        category = "network timeout" if isinstance(reason, TimeoutError) else "network transport failure"
        raise RouteFailure(category, stage=name) from None
    except json.JSONDecodeError:
        raise RouteFailure("invalid GitHub metadata JSON", stage=name) from None
    except OSError:
        raise RouteFailure("local I/O failure", stage=name) from None
    except Exception:
        raise RouteFailure("metadata or integrity check failed", stage=name) from None


def strict_denial(url, **kwargs):
    headers = {}
    status, _, location = request(url, error_headers=headers, **kwargs)
    if status in (403, 429) and not location and urlsplit(url).netloc in ("api.github.com", "github.com"):
        delay = rate_limit_delay(headers, time.time())
        if delay is None:
            print(f"Anonymous HTTP {status}: no rate-limit reset information; stopping.", flush=True)
        elif delay > 120:
            print(f"Anonymous HTTP {status}: rate-limit window exceeds 120s; stopping.", flush=True)
        else:
            print(f"Anonymous HTTP {status}: rate-limit headers require a {delay}s wait before one strict recheck.", flush=True)
            time.sleep(delay)
            status, _, location = request(url, **kwargs)
    if status != 404 or location:
        raise http_failure(status, "anonymous unredirected 404 required")


def rate_limit_delay(headers, now):
    # GitHub documents a Retry-After delay or the reset time for a fully
    # exhausted bucket. Conflicting headers cannot shorten either wait.
    delay = None
    retry = headers.get("Retry-After", "")
    if re.fullmatch(r"[0-9]{1,10}", retry):
        delay = int(retry) + 1
    if headers.get("X-RateLimit-Remaining") == "0":
        reset = headers.get("X-RateLimit-Reset", "")
        if not re.fullmatch(r"[0-9]{1,12}", reset) or int(reset) < int(now):
            return None
        delay = max(delay or 0, int(reset) - int(now) + 1)
    return delay


def json_call(url, token, *, method="GET", value=None, expect=200):
    status, body, _ = request(url, method=method, token=token,
                              data=None if value is None else json.dumps(value).encode(),
                              mime=None if value is None else "application/json")
    if status != expect:
        raise http_failure(status, "unexpected GitHub API response")
    return json.loads(body) if body else None


def read_asset(url, token, max_bytes):
    import urllib.request
    from probe_private_release import NoRedirect
    from urllib.error import HTTPError
    accept = "application/octet-stream"
    strict_denial(url, accept=accept)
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
                raise http_failure(exc.code, "unexpected authenticated download response") from None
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
    strict_denial(BASE)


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
    strict_denial(html)
    return slug


def browser_asset(asset, slug, name):
    expected = f"https://github.com/{REPO}/releases/download/{slug}/{name}"
    if asset.get("browser_download_url") != expected:
        raise RuntimeError("Unexpected canonical asset path")
    strict_denial(expected)


def input_draft(token, release_id):
    if release_id != INPUT_DRAFT_ID:
        raise RuntimeError("Input ID differs from the authorized draft")
    url = f"{BASE}/releases/{release_id}"
    metadata = json_call(url, token)
    strict_denial(url)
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
    with stage("private repository"):
        private_repo(token)
    phase, release_id, file = sys.argv[1:]
    path = Path(file)
    if phase == "fetch":
        with stage("input draft"):
            url = input_draft(token, release_id)
        with stage("input read and integrity"):
            data = read_asset(url, token, INPUT_SIZE)
            if len(data) != INPUT_SIZE or hashlib.sha256(data).hexdigest() != INPUT_SHA:
                raise RuntimeError("Revision B archive identity mismatch")
            with path.open("xb") as output:
                output.write(data)
        print("One authorized Revision B input verified.")
    elif phase == "deliver":
        with stage("input recheck"):
            input_url = input_draft(token, release_id)
        deliver(path, token, input_url)

    else:
        raise RuntimeError("Unsupported operation")


def deliver(path, token, input_url, *, synthetic=False):
    name = "synthetic-transport.bin" if synthetic else IPA_NAME
    if synthetic != (input_url is None):
        raise RouteFailure("invalid input scope", stage="local IPA")
    with stage("local IPA"):
        if path.name != name or not 0 < path.stat().st_size <= MAX_IPA:
            raise RuntimeError("Unexpected IPA output")
        data = path.read_bytes()
        prefix = "rally-synthetic-delivery" if synthetic else "rally-native-owner"
        tag = f"{prefix}-{os.environ['GITHUB_RUN_ID']}"
        if not re.fullmatch(rf"{prefix}-[0-9]+", tag):
            raise RuntimeError("Invalid run identity")
    with stage("create result draft"):
        result = json_call(BASE + "/releases", token, method="POST",
                           value={"tag_name": tag, "name": "Synthetic delivery check" if synthetic else "Sega Rally Native private IPA", "draft": True},
                           expect=201)
        rid = result.get("id")
        if type(rid) is not int or rid <= 0:
            raise RuntimeError("Unexpected result draft ID")
    draft = BASE + f"/releases/{rid}"
    output_url = None
    delivered = False
    try:
        with stage("verify result draft"):
            strict_denial(draft)
            upload = f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets"
            slug = check_draft(result, rid, tag)
            if result.get("upload_url") != upload + "{?name,label}":
                raise RuntimeError("Invalid result upload route")
        with stage("upload IPA"):
            # Never replay a POST when its outcome is unknown.
            status, returned, _ = request(upload + "?name=" + name, method="POST", token=token,
                                          data=data, mime="application/octet-stream")
            if status != 201:
                raise http_failure(status, "unexpected upload response")
            asset = json.loads(returned)
            output_url = asset_url(asset)
        with stage("verify result asset metadata"):
            digest = hashlib.sha256(data).hexdigest()
            if (asset.get("name") != name or asset.get("size") != len(data)
                    or asset.get("digest") != "sha256:" + digest or asset.get("state") != "uploaded"):
                raise RuntimeError("Unexpected result asset metadata")
            browser_asset(asset, slug, name)
        with stage("read back IPA"):
            received = read_asset(output_url, token, MAX_IPA)
            if len(received) != len(data) or hashlib.sha256(received).hexdigest() != digest:
                raise RuntimeError("Private result bytes differ")
        with stage("recheck result draft"):
            final = json_call(draft, token)
            check_draft(final, rid, tag, slug)
            final_assets = final.get("assets", [])
            if (len(final_assets) != 1 or asset_url(final_assets[0]) != output_url
                    or final_assets[0].get("digest") != "sha256:" + digest):
                raise RuntimeError("Private result verification failed")
        if synthetic:
            with stage("remove synthetic result"):
                json_call(output_url, token, method="DELETE", expect=204)
                output_url = None
                json_call(draft, token, method="DELETE", expect=204)
                if request(asset_url(asset), token=token)[0] not in (404, 410) or request(draft, token=token)[0] not in (404, 410):
                    raise RuntimeError("Synthetic deletion could not be verified")
            print("Synthetic delivery verified and removed.")
            return
        delivered = True
        with stage("remove single-use input"):
            json_call(input_url, token, method="DELETE", expect=204)
            if request(input_url, token=token)[0] not in (404, 410):
                raise RuntimeError("Input deletion could not be verified")
        print("Private IPA receipt verified. Single-use input removed.")
    except RouteFailure as primary:
        if not delivered:
            try:
                with stage("remove failed result draft"):
                    # If the upload's outcome was unknown, enumerate only
                    # this new draft to find any asset the server committed.
                    if output_url is None:
                        metadata = json_call(draft, token)
                        if metadata.get("id") != rid or metadata.get("tag_name") != tag or metadata.get("draft") is not True:
                            raise RuntimeError("Cannot establish draft ownership for cleanup")
                        assets = metadata.get("assets", [])
                        if len(assets) > 1 or any(a.get("name") != name for a in assets):
                            raise RuntimeError("Unexpected assets in failed draft")
                        if assets:
                            output_url = asset_url(assets[0])
                    if output_url:
                        json_call(output_url, token, method="DELETE", expect=204)
                    json_call(draft, token, method="DELETE", expect=204)
                    for resource in (output_url, draft):
                        if resource and request(resource, token=token)[0] not in (404, 410):
                            raise RuntimeError("Failed result cleanup could not be verified")
            except RouteFailure as cleanup:
                print("Private transfer cleanup: " + cleanup.diagnostic(), file=sys.stderr)
        raise primary


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except RouteFailure as failure:
        sys.exit("Private transfer stopped: " + failure.diagnostic())
    except Exception:
        sys.exit("Private transfer stopped: invalid invocation or unexpected local failure.")
