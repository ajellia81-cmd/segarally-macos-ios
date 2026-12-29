import hashlib
import unittest

from route_contract import Reply, RouteError, check_private_receipt, validate_target


class TestRouteContract(unittest.TestCase):
    payload = b"synthetic receipt only\n"

    def test_exact_target(self):
        target = dict(host="storage.invalid", path="/rally/one-shot")
        validate_target("https://storage.invalid/rally/one-shot", **target)
        for url in (
            "http://storage.invalid/rally/one-shot",
            "https://storage.invalid:443/rally/one-shot",
            "https://storage.invalid/other/one-shot",
            "https://storage.invalid@other.invalid/rally/one-shot",
            "https://storage.invalid/rally/one-shot?unexpected=yes",
        ):
            with self.subTest(url=url), self.assertRaises(RouteError):
                validate_target(url, **target)

    def test_private_round_trip(self):
        for denied in (401, 403, 404):
            with self.subTest(denied=denied):
                check_private_receipt(
                    lambda authorized: Reply(200, self.payload) if authorized else Reply(denied, b""),
                    self.payload,
                )

    def test_never_reads_authorized_when_anonymous_is_inconclusive(self):
        for reply in (Reply(200, self.payload), Reply(302, b""), Reply(429, b""),
                      Reply(503, b""), Reply(404, b"", redirected=True)):
            calls = []

            def fetch(authorized):
                calls.append(authorized)
                return reply

            with self.subTest(reply=reply), self.assertRaises(RouteError):
                check_private_receipt(fetch, self.payload)
            self.assertEqual(calls, [False])

    def test_rejects_damaged_or_redirected_receipt(self):
        damaged = bytes([self.payload[0] ^ 1]) + self.payload[1:]
        self.assertNotEqual(hashlib.sha256(damaged).digest(), hashlib.sha256(self.payload).digest())
        for result in (Reply(200, damaged), Reply(200, b""), Reply(403, b""),
                       Reply(200, self.payload, redirected=True)):
            with self.subTest(result=result), self.assertRaises(RouteError):
                check_private_receipt(lambda ok: result if ok else Reply(404, b""), self.payload)


if __name__ == "__main__":
    unittest.main()
