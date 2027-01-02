"""Guarantees of ci-flutter.yaml and release-flutter.yaml that live in the YAML, not in flutter_release.py."""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"
CI = (WORKFLOWS / "ci-flutter.yaml").read_text(encoding="utf-8")
RELEASE = (WORKFLOWS / "release-flutter.yaml").read_text(encoding="utf-8")


def jobs(text):
    body = text.split("\njobs:\n", 1)[1]
    names = list(re.finditer(r"^  ([\w-]+):$", body, re.MULTILINE))
    ends = [match.start() for match in names[1:]] + [len(body)]
    return {match.group(1): body[match.start():end] for match, end in zip(names, ends)}


def steps(job):
    """(name, text) of every step, in order."""
    parts = re.split(r"^      - ", job, flags=re.MULTILINE)[1:]
    return [(part.split("\n", 1)[0].removeprefix("name: "), part) for part in parts]


def order(job, *names):
    found = [name for name, _ in steps(job)]
    return [found.index(name) for name in names]


def step(job, name):
    return dict(steps(job))[name]


class Ci(unittest.TestCase):
    def test_no_secrets(self):
        self.assertNotIn("secrets.", CI)
        self.assertNotRegex(CI, r"(?m)^    secrets:")

    def test_native_library_is_verified_before_use(self):
        script = step(jobs(CI)["ci"], "Install native test library")
        self.assertLess(script.index("| sha256sum -c -"), script.index("tar -xzf"))

    def test_order_and_drift_check(self):
        positions = order(
            jobs(CI)["ci"], "Validate inputs and lockfile", "Write synthetic .env", "Install dependencies",
            "Check formatting", "Analyze", "Run tests", "Verify working tree unchanged",
        )
        self.assertEqual(positions, sorted(positions))
        self.assertIn("flutter pub get --enforce-lockfile", CI)
        self.assertNotRegex(CI, r"flutter (analyze|test|build apk --debug)(?![^\n]*(--no-pub|\"\$\{args))")


class Common(unittest.TestCase):
    def test_actions_are_pinned_and_checkouts_keep_no_credentials(self):
        for text in (CI, RELEASE):
            for uses in re.findall(r"^\s+(?:- )?uses: (\S+)", text, re.MULTILINE):
                self.assertRegex(uses, r"^(\./.+|[\w.-]+/[\w.-]+@[0-9a-f]{40})$")
            for job in jobs(text).values():
                for _, body in steps(job) if "\n    steps:\n" in job else []:
                    if "actions/checkout@" in body:
                        self.assertIn("persist-credentials: false", body)

    def test_token_is_read_only_by_default(self):
        for text in (CI, RELEASE):
            self.assertIn("\npermissions:\n  contents: read\n", text)


class Release(unittest.TestCase):
    def setUp(self):
        self.jobs = jobs(RELEASE)

    def test_tests_run_without_secrets(self):
        self.assertIn("uses: ./.github/workflows/ci-flutter.yaml", self.jobs["verify"])
        self.assertNotIn("secrets", self.jobs["verify"])
        self.assertIn("needs: verify", self.jobs["build"])
        self.assertNotIn("secrets.", self.jobs["release"])

    def test_only_the_release_job_can_write(self):
        self.assertEqual(RELEASE.count("contents: write"), 2)  # the header comment and the release job
        self.assertIn("contents: write", self.jobs["release"])

    def test_release_is_a_new_draft(self):
        create = step(self.jobs["release"], "Create draft GitHub release")
        self.assertIn("args=(--draft --verify-tag)", create)
        self.assertIn("refusing to replace it", create)
        self.assertLess(create.index("releases?per_page"), create.index("gh release create"))
        self.assertNotRegex(RELEASE, r"gh release (edit|delete|upload)|--draft=false|--clobber|--latest")

    def test_build_order(self):
        positions = order(
            self.jobs["build"], "Checkout the tag", "Require the tested commit", "Require release inputs and secrets",
            "Resolve version from the tag and pubspec.yaml", "Write and validate the production .env",
            "Install dependencies", "Generate release plugin registrant", "Set up release signing",
            "Build universal and ABI-split APKs", "Remove signing material", "Verify the lockfile is unchanged",
            "Verify APKs (signer, package, version, minSdk, ABIs, bundled config)", "Remove backend config",
            "Upload verified APKs",
        )
        self.assertEqual(positions, sorted(positions))

    def test_signing_material_and_config_are_always_removed(self):
        build = self.jobs["build"]
        self.assertIn("if: always()", step(build, "Remove signing material"))
        self.assertIn('rm -f android/key.properties "$RUNNER_TEMP/release.jks"', build)
        self.assertIn("if: always()", step(build, "Remove backend config"))
        self.assertIn("umask 077", step(build, "Set up release signing"))

    def test_upload_holds_only_verified_files(self):
        paths = re.findall(r"^            (\S.*)$", step(self.jobs["build"], "Upload verified APKs"), re.MULTILINE)
        self.assertTrue(paths)
        for path in paths:
            self.assertTrue(path.startswith("${{ runner.temp }}/release-out/"), path)
        self.assertIn("if-no-files-found: error", self.jobs["build"])

    def test_release_signing_is_required_and_the_lock_is_frozen(self):
        script = step(self.jobs["build"], "Build universal and ABI-split APKs")
        self.assertIn('REQUIRE_RELEASE_SIGNING: "true"', script)
        self.assertEqual(script.count("flutter build apk --release --no-pub"), 2)
        self.assertIn("flutter pub get --enforce-lockfile", self.jobs["build"])
        self.assertNotIn("cache: true", self.jobs["build"])

    def test_registrant_is_regenerated_with_the_lock_unchanged(self):
        script = step(self.jobs["build"], "Generate release plugin registrant")
        before = script.index("sha256sum pubspec.lock .dart_tool/package_config.json >")
        build = script.index("flutter build apk --release --config-only")
        self.assertLess(before, build)
        self.assertLess(build, script.index("sha256sum -c"))

    def test_hashes_are_checked_before_the_draft(self):
        positions = order(self.jobs["release"], "Check the tag and artifact hashes", "Create draft GitHub release")
        self.assertEqual(positions, sorted(positions))

    def test_nothing_is_echoed_or_traced(self):
        self.assertNotRegex(RELEASE + CI, r"set -[a-wyz]*x|cat \.env|echo \"?\$(DOTENV|KEY)")

    def test_no_expression_inside_scripts(self):
        for text in (CI, RELEASE):
            for block in re.findall(r"^        run: [|>]-?\n((?:          .*\n|\n)+)", text, re.MULTILINE):
                self.assertNotIn("${{", block)


if __name__ == "__main__":
    unittest.main()
