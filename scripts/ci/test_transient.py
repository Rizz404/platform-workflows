import contextlib
import io
import os
import sys
import tempfile
import unittest
from transient import classify, main


def python(code):
    return ["--", sys.executable, "-c", code]


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv, sleep=lambda _: None)
    return code, out.getvalue()


class TestClassify(unittest.TestCase):
    def test_classification(self):
        for text, expected in [
            ("npm error request failed, reason: getaddrinfo EAI_AGAIN registry.npmjs.org", "unreachable"),
            ('Get "https://vuln.go.dev/index/db.json.gz": dial tcp: i/o timeout', "unreachable"),
            ("npm error 503 Service Unavailable - POST https://registry.npmjs.org/-/npm/v1/security/advisories/bulk", "unreachable"),
            ("GET https://mirror.gcr.io/v2/aquasec/trivy-db: TOOMANYREQUESTS", "unreachable"),
            ("found 3 vulnerabilities (1 high)\nnpm error ETIMEDOUT", "findings"),
            ("Vulnerability #1: GO-2026-6859\nconnection reset by peer", "findings"),
            ('Get "https://ghcr.io/v2/": context deadline exceeded (Client.Timeout exceeded while awaiting headers)', "unreachable"),
            ("error: POST http://127.0.0.1:18503/-/npm/v1/security/advisories/bulk - 503", "unreachable"),
            ('go: golang.org/x/vuln@v1.10.0: Get "https://proxy.golang.org/x/@v/v1.10.0.info": read tcp 10.0.0.1:1->1.1.1.1:443: wsarecv: An existing connection was forcibly closed', "unreachable"),
            ("error: POST http://registry/-/npm/v1/security/advisories/bulk - 404", "failed"),
            ("error NU1301:   Resource temporarily unavailable (api.nuget.org:443)", "unreachable"),
            ("error : The download of 'https://api.nuget.org/v3-flatcontainer/a/1.0.0/a.nupkg' timed out because no data was received for 60000ms.", "unreachable"),
            ("FAIL: TestSomething", "failed"),
            ("error NU1301:   Name or service not known (api.nuget.org:443)", "unreachable"),
            ("error:   The HTTP request to 'GET https://api.nuget.org/v3/index.json' has timed out after 100000ms.", "unreachable"),
            ("error NU1004: The packages lock file is inconsistent with the project dependencies.", "failed"),
            ("App.csproj: Newtonsoft.Json 12.0.1 Severity: High\nwarning: Name or service not known", "findings"),
            ("npm error code E404", "failed"),
            # Recorded from Composer 2.11, which wraps messages at 80 columns.
            ("  curl error 6 while downloading https://repo.nope.invalid/packages.json: Cou  \n  ld not resolve host: repo.nope.invalid", "unreachable"),
            ("  curl error 7 while downloading https://packagist.org/api/security-advisorie  \n  s/: Failed to connect to packagist.org:443 after 0 ms: Could not connect to  \n   server", "unreachable"),
            ("    Failed to download a/b from dist: curl error 6 while downloading https://dist.nope.invalid/b.zip: Could not resolve host: dist.nope.invalid", "unreachable"),
            ('  The "http://127.0.0.1:8123/503/packages.json" file could not be downloaded   \n  (HTTP/1.1 503 Service Unavailable)', "unreachable"),
            ('  The "https://packagist.org/api/security-advisories/" file could not be downloaded (HTTP/2 502 )', "unreachable"),
            ('  The "https://repo.packagist.org/p2/a/b.json" file could not be downloaded (HTTP/2 404 )', "failed"),
            ("curl error 60 while downloading https://repo.example/packages.json: SSL certificate problem", "failed"),
            ("Found 6 security vulnerability advisories affecting 1 package:\n| Title | Denial of service bypasses the rate limit |", "findings"),
            ("Found 1 security vulnerability advisory affecting 1 package:\ncurl error 28 while downloading", "findings"),
            ("No security vulnerability advisories found.\nFound 1 abandoned package:\n| swiftmailer/swiftmailer | rate limit |", "findings"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(classify(text), expected)


class TestMain(unittest.TestCase):
    def test_success_runs_once(self):
        code, out = run(["--label", "x", "--delays", "0,0"] + python("print('ok')"))
        self.assertEqual((code, out.strip()), (0, "ok"))

    def test_unreachable_is_skipped_with_warning(self):
        code, out = run(["--label", "npm audit", "--delays", "0,0"] + python("import sys; print('ECONNRESET'); sys.exit(1)"))
        self.assertEqual(code, 0)
        self.assertIn("::warning title=npm audit skipped::npm audit was unreachable or timed out after 3 attempts", out)

    def test_unreachable_can_fail(self):
        code, out = run(["--label", "x", "--delays", "0", "--on-unreachable", "fail"] + python("import sys; print('ETIMEDOUT'); sys.exit(7)"))
        self.assertEqual(code, 75)
        self.assertIn("::error title=x::", out)

    def test_code_mode_returns_75_without_error_annotation(self):
        code, out = run(["--label", "x", "--delays", "0", "--on-unreachable", "code"] + python("import sys; print('ETIMEDOUT'); sys.exit(7)"))
        self.assertEqual(code, 75)
        self.assertIn("::notice title=x::", out)
        self.assertNotIn("::error", out)

    def test_findings_keep_exit_code_without_retry(self):
        code, out = run(["--label", "x", "--delays", "0,0"] + python("import sys; print('2 vulnerabilities'); print('ETIMEDOUT'); sys.exit(3)"))
        self.assertEqual(code, 3)
        self.assertEqual(out.count("2 vulnerabilities"), 1)

    def test_other_failure_keeps_exit_code_without_retry(self):
        code, out = run(["--label", "x", "--delays", "0,0"] + python("import sys; print('boom'); sys.exit(4)"))
        self.assertEqual((code, out.count("boom")), (4, 1))

    def test_recovers_after_transient_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = os.path.join(tmp, "seen")
            script = (
                "import os, sys\n"
                f"m = {marker!r}\n"
                "if os.path.exists(m): print('ok'); sys.exit(0)\n"
                "open(m, 'w').close(); print('EAI_AGAIN'); sys.exit(1)\n"
            )
            code, out = run(["--label", "x", "--delays", "0,0"] + python(script))
        self.assertEqual(code, 0)
        self.assertNotIn("skipped", out)
        self.assertIn("ok", out)

    def test_timeout_counts_as_unreachable(self):
        code, out = run(["--label", "x", "--delays", "0", "--attempt-timeout", "0.3"] + python("import time; time.sleep(30)"))
        self.assertEqual(code, 0)
        self.assertIn("skipped", out)

    def test_summary_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.md")
            os.environ["GITHUB_STEP_SUMMARY"] = path
            try:
                run(["--label", "x", "--delays", "0"] + python("import sys; print('ENOTFOUND'); sys.exit(1)"))
            finally:
                del os.environ["GITHUB_STEP_SUMMARY"]
            with open(path, encoding="utf-8") as file:
                self.assertIn("SKIPPED: x was unreachable or timed out", file.read())

    def test_requires_separator_and_command(self):
        self.assertEqual(main(["--label", "x"]), 2)
        with self.assertRaises(SystemExit):
            main(["--label", "x", "--"])


if __name__ == "__main__":
    unittest.main()
