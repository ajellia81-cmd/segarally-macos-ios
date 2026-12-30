"""Local transport tests with synthetic bytes; never contact GitHub."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import game_transport as g


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / g.IPA_NAME
        self.data = b"synthetic delivery bytes"
        self.path.write_bytes(self.data)
        self.input = g.BASE + "/releases/assets/10"
        self.output = g.BASE + "/releases/assets/20"
        self.draft = g.BASE + "/releases/30"
        self.tag = "rally-native-owner-99"
        self.slug = "untagged-01234567890123456789"
        self.asset = {"id": 20, "name": g.IPA_NAME, "size": len(self.data),
                      "state": "uploaded", "digest": "sha256:" + hashlib.sha256(self.data).hexdigest(),
                      "browser_download_url": f"https://github.com/{g.REPO}/releases/download/{self.slug}/{g.IPA_NAME}"}
        self.info = {"id": 30, "draft": True, "tag_name": self.tag,
                     "html_url": f"https://github.com/{g.REPO}/releases/tag/{self.slug}",
                     "author": {"login": "ajellia81-cmd"},
                     "upload_url": f"https://uploads.github.com/repos/{g.REPO}/releases/30/assets{{?name,label}}",
                     "assets": [self.asset]}
        self.deletes = []
        self.uploads = 0
        self.mode = "ok"
        def fake_request(url, **kw):
            if kw.get("method") == "POST":
                self.uploads += 1
                if self.mode == "timeout":
                    raise TimeoutError("sensitive details")
                return 201, json.dumps(self.asset).encode(), None
            if self.mode == "quota" and not kw.get("token") and url == self.draft:
                return 403, b"", None
            if self.mode == "cleanup-failure" and kw.get("token") and url == self.output:
                return 403, b"", None
            return 404, b"", None
        def fake_json(url, token, *, method="GET", value=None, expect=200):
            if method == "DELETE":
                self.deletes.append(url)
                return None
            if method == "POST":
                self.assertTrue(value["draft"])
                return self.info
            self.assertEqual(url, self.draft)
            return self.info
        for patcher in (
            patch.dict(g.os.environ, {"GITHUB_RUN_ID": "99"}),
            patch.object(g, "request", side_effect=fake_request),
            patch.object(g, "json_call", side_effect=fake_json),
            patch.object(g, "read_asset", side_effect=lambda *args: b"wrong" if self.mode in ("bad-bytes", "cleanup-failure") else self.data),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_success_verifies_then_removes_input(self):
        g.deliver(self.path, "synthetic", self.input)
        self.assertEqual(self.deletes, [self.input])
        self.assertEqual(self.uploads, 1)

    def test_synthetic_removes_its_own_draft_only(self):
        path = self.path.with_name("synthetic-transport.bin")
        path.write_bytes(self.data)
        self.info["tag_name"] = "rally-synthetic-delivery-99"
        self.asset["name"] = path.name
        self.asset["browser_download_url"] = self.asset["browser_download_url"].replace(g.IPA_NAME, path.name)
        g.deliver(path, "synthetic", None, synthetic=True)
        self.assertEqual(self.deletes, [self.output, self.draft])
        self.assertEqual(self.uploads, 1)

    def test_upload_timeout_is_classified_and_never_replayed(self):
        self.mode = "timeout"
        with self.assertRaises(g.RouteFailure) as cm:
            g.deliver(self.path, "synthetic", self.input)
        self.assertEqual(cm.exception.diagnostic(), "upload IPA: network timeout")
        self.assertEqual(self.uploads, 1)
        self.assertEqual(self.deletes, [self.output, self.draft])

    def test_anonymous_403_stops_before_upload(self):
        self.mode = "quota"
        self.info["assets"] = []
        with self.assertRaises(g.RouteFailure) as cm:
            g.deliver(self.path, "synthetic", self.input)
        self.assertEqual(cm.exception.diagnostic(), "verify result draft: anonymous unredirected 404 required (HTTP 403)")
        self.assertEqual(self.uploads, 0)
        self.assertEqual(self.deletes, [self.draft])

    def test_corruption_preserves_input(self):
        self.mode = "bad-bytes"
        with self.assertRaises(g.RouteFailure) as cm:
            g.deliver(self.path, "synthetic", self.input)
        self.assertEqual(cm.exception.stage, "read back IPA")
        self.assertEqual(self.deletes, [self.output, self.draft])

    def test_cleanup_failure_does_not_hide_primary_error(self):
        self.mode = "cleanup-failure"
        with patch("sys.stderr") as err, self.assertRaises(g.RouteFailure) as cm:
            g.deliver(self.path, "synthetic", self.input)
        self.assertEqual(cm.exception.stage, "read back IPA")
        self.assertTrue(any("remove failed result draft" in str(call) for call in err.write.call_args_list))
        self.assertNotIn(self.input, self.deletes)


if __name__ == "__main__":
    unittest.main()
