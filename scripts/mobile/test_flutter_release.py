import argparse
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import flutter_release as release

CERT = "3cb92848113a05569dc0647b1d1563d094b47ad167f0ee2ffdf382591c546feb"
OTHER = "c48112390477dbbdae99e54068eddccdc547ca7b8e18a7f2cea4a84fd98b6ccf"
# Real `apksigner verify --verbose --print-certs` output (build-tools 36.0.0) of a released APK.
CERTS = f"""Verifies
Verified using v1 scheme (JAR signing): false
Verified using v2 scheme (APK Signature Scheme v2): true
Verified using v3 scheme (APK Signature Scheme v3): false
Verified for SourceStamp: false
Number of signers: 1
Signer #1 certificate DN: CN=Ikuyo Finance, OU=, O=, L=, ST=, C=ID
Signer #1 certificate SHA-256 digest: {CERT}
Signer #1 certificate SHA-1 digest: 6201070262f3d7563cc6c62f6ed8304768f61e39
Signer #1 public key SHA-256 digest: ed06224e32781e7c275013f658d92fb9439418fbfaec5cc00641b60c2f40ebb1
"""
ENV = b"SUPABASE_URL=https://abcdefgh.supabase.co\nSUPABASE_ANON_KEY=" + b"a" * 40 + b"\n"
KEYS = ["SUPABASE_URL", "SUPABASE_ANON_KEY"]


def badging(code=7, name="1.2.0", abis=("arm64-v8a", "armeabi-v7a", "x86_64"), package="com.example.app", sdk=24):
    return (
        f"package: name='{package}' versionCode='{code}' versionName='{name}' platformBuildVersionName='16'\n"
        f"minSdkVersion:'{sdk}'\n"
        "targetSdkVersion:'36'\n"
        "native-code: " + " ".join(f"'{abi}'" for abi in abis) + "\n"
    )


class Signer(unittest.TestCase):
    def rejected(self, output):
        with self.assertRaises(release.Rejected):
            release.check_signer(output, CERT)

    def test_old_and_new_apksigner_grammar(self):
        release.check_signer(CERTS, CERT)
        for label in ("V2 Signer: ", "V3.0 Signer: ", "Signer: "):
            release.check_signer(CERTS.replace("Signer #1 ", label), CERT)
        release.check_signer(CERTS + f"Source Stamp Signer: certificate SHA-256 digest: {OTHER}\n", CERT)

    def test_unsafe_outputs_are_rejected(self):
        digest = f"certificate SHA-256 digest: {CERT}"
        no_leaf = "\n".join(line for line in CERTS.split("\n") if digest not in line)
        for output in (
            "",
            CERTS.replace(CERT, OTHER),
            CERTS.replace(CERT, CERT.upper()),
            CERTS.replace(CERT, CERT[1:]),
            CERTS.replace(CERT, CERT + " "),
            CERTS.replace("Number of signers: 1\n", ""),
            CERTS.replace("Number of signers: 1", "Number of signers: 2"),
            CERTS.replace("\n", "\r\n"),
            CERTS + f"Signer #2 {digest}\n",
            CERTS.replace("Signer #1 certificate SHA-256", "  Signer #1 certificate SHA-256"),
            CERTS.replace("Signer #1 certificate SHA-256", "V3.1 Signer: (minSdkVersion=33) certificate SHA-256"),
            no_leaf,
            no_leaf.replace("public key SHA-256 digest: ", f"public key SHA-256 digest: {CERT} "),
            no_leaf + f"Source Stamp Signer: {digest}\n",
            no_leaf.replace("CN=Ikuyo Finance", f"CN={CERT}"),
            CERTS + f"V3.2 Hybrid PQC Signer: {digest}\n",
            CERTS.replace(CERT, CERT + "0"),
            CERTS.replace(CERT, CERT[1:] + "g"),
            CERTS.replace(CERT, ":".join(CERT[i:i + 2] for i in range(0, 64, 2))),
            "Number of signers: 1\n\ufeff" + f"V2 Signer: {digest}\n",
        ):
            with self.subTest(output=output[:80]):
                self.rejected(output)


class Badging(unittest.TestCase):
    def check(self, output, abis=("arm64-v8a", "armeabi-v7a", "x86_64")):
        release.check_badging(output, "com.example.app", 7, "1.2.0", 24, abis)

    def test_expected(self):
        self.check(badging())

    def test_mismatches_are_rejected(self):
        for output in (
            badging(code=8),
            badging(code=70),
            badging(name="1.2.1"),
            badging(package="com.example.other"),
            badging(sdk=23),
            badging(abis=("arm64-v8a",)),
            badging(abis=("arm64-v8a", "armeabi-v7a", "x86", "x86_64")),
            badging() + "alt-native-code: 'x86'\n",
            badging() + badging(),
            "",
        ):
            with self.subTest(output=output[:80]), self.assertRaises(release.Rejected):
                self.check(output)


class Env(unittest.TestCase):
    def test_production_config(self):
        release.check_env(ENV, KEYS)

    def test_unsafe_configs_are_rejected(self):
        key = b"SUPABASE_ANON_KEY=" + b"a" * 40 + b"\n"
        urls = (
            "http://abcdefgh.supabase.co", "https://127.0.0.1", "https://10.0.0.5", "https://[::ffff:192.168.1.1]",
            "https://localhost", "https://backend", "https://api.internal", "https://example.com",
            "https://user@abcdefgh.supabase.co", "https://abcdefgh.supabase.co/rest", "https://abcdefgh.supabase.co?a=1",
            "https://abcdefgh.supabase.co:0", "https://placeholder.supabase.co", "",
        )
        cases = [b"SUPABASE_URL=" + url.encode() + b"\n" + key for url in urls]
        cases += [
            b"",
            ENV.rstrip(b"\n"),
            ENV.replace(b"\n", b"\r\n"),
            ENV + b"EXTRA=1\n",
            ENV + key,
            key,
            ENV.replace(b"a" * 40, b"short"),
            ENV.replace(b"a" * 40, b"qa-synthetic-not-a-real-key"),
            ENV.replace(b"a" * 40, b"a" * 20 + b" b"),
        ]
        for raw in cases:
            with self.subTest(raw=raw[:60]), self.assertRaises(release.Rejected):
                release.check_env(raw, KEYS)

    def test_values_are_never_in_the_error(self):
        secret = "s3cr3t-value-that-is-long-enough!"
        with self.assertRaises(release.Rejected) as caught:
            release.check_env(b"API_KEY=" + secret.encode() + b"\n", ["API_KEY"])
        self.assertNotIn(secret, str(caught.exception))


class Repository(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-q")

    def git(self, *args):
        config = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
        subprocess.run(["git", *config, *args], cwd=self.root, check=True, capture_output=True)

    def commit(self, version, tag=None, subject="chore: release"):
        (self.root / "pubspec.yaml").write_text(f"name: app\nversion: {version}\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", subject)
        if tag:
            self.git("tag", tag)


class Version(Repository):
    def rejected(self, tag, message):
        with self.assertRaisesRegex(release.Rejected, message):
            release.resolve_version(self.root, tag)

    def test_resolves(self):
        self.commit("1.0.0+1", "v1.0.0")
        self.commit("1.1.0+2", "v1.1.0")
        result = release.resolve_version(self.root, "v1.1.0")
        self.assertEqual((result["build-name"], result["build-number"]), ("1.1.0", "2"))
        self.assertRegex(result["commit"], "^[0-9a-f]{40}$")
        self.assertEqual(release.previous_tag(self.root, "v1.1.0"), "v1.0.0")

    def test_tag_format_and_pubspec(self):
        self.commit("1.0.0+1", "v1.0.1")
        self.rejected("1.0.0", "invalid version tag")
        self.rejected("v1.0.0-rc1", "invalid version tag")
        self.rejected("v1.0.1", "does not match")
        for version in ("1.0.0", "1.0.0+0", "1.0.0+a"):
            with self.subTest(version=version), self.assertRaises(release.Rejected):
                release.pubspec_version(f"version: {version}\n")
        with self.assertRaises(release.Rejected):
            release.pubspec_version("version: 1.0.0+1\nversion: 1.0.0+1\n")

    def test_tag_must_exist_and_point_at_head(self):
        self.commit("1.0.0+1")
        self.rejected("v1.0.0", "failed")
        self.git("tag", "v1.0.0")
        self.commit("1.0.0+1", subject="fix: later")
        self.rejected("v1.0.0", "is not tag")

    def test_build_number_must_grow(self):
        self.commit("1.0.0+5", "v1.0.0")
        self.commit("1.1.0+5", "v1.1.0")
        self.rejected("v1.1.0", "build number")

    def test_newer_tag_blocks_an_older_release(self):
        self.commit("2.0.0+2", "v2.0.0")
        self.commit("1.0.0+3", "v1.0.0")
        self.rejected("v1.0.0", "must be greater than v2.0.0")


class Apks(Repository):
    def setUp(self):
        super().setUp()
        self.commit("1.2.0+7", "v1.2.0")
        self.source = self.root / "build/app/outputs/flutter-apk"
        self.source.mkdir(parents=True)
        (self.root / ".env").write_bytes(ENV)
        self.write_apks(ENV)
        self.args = argparse.Namespace(
            tag="v1.2.0", build_name="1.2.0", build_number=7, app_name="my-app", package="com.example.app",
            min_sdk=24, cert=CERT, keys=" ".join(KEYS), out=str(self.root / "out"),
        )

    def write_apks(self, env):
        for abi, _, _ in release.ABIS:
            name = "app-release.apk" if abi == "universal" else f"app-{abi}-release.apk"
            with zipfile.ZipFile(self.source / name, "w") as archive:
                archive.writestr("classes.dex", abi)
                if env is not None:
                    archive.writestr(release.BUNDLED_ENV, env)

    def tool(self, certs=CERTS, code=0, badge=None):
        def run(command):
            if command[0] == "apksigner":
                return code, certs, ""
            if badge:
                return 0, badge, ""
            name = Path(command[-1]).name
            for abi, multiplier, abis in release.ABIS:
                if name == ("app-release.apk" if abi == "universal" else f"app-{abi}-release.apk"):
                    return 0, badging(multiplier * 1000 + 7, abis=abis), ""
        return run

    def verify(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            release.verify_apks(self.root, self.args, ("36.0.0", "apksigner", "aapt2"), run=self.tool(**kwargs))

    def test_verified_release_hashes_and_notes(self):
        self.verify()
        out = Path(self.args.out)
        release.check_hashes(out, "my-app", "v1.2.0")
        self.assertIn(f"signer_cert_sha256={CERT}\n", (out / "release-manifest.txt").read_text(encoding="utf-8"))
        self.commit("1.2.0+7", subject="feat(ui): add dark mode")
        args = argparse.Namespace(tag="v1.2.0", app_name="my-app", min_sdk=24, cert=CERT, dir=str(out))
        notes = release.release_notes(self.root, args)
        self.assertIn("- add dark mode\n", notes)
        self.assertIn("Android 7.0 (API 24) or higher", notes)
        (out / "my-app-v1.2.0-x86_64.apk").write_bytes(b"changed")
        with self.assertRaisesRegex(release.Rejected, "checksum"):
            release.check_hashes(out, "my-app", "v1.2.0")

    def test_missing_checksum_line_is_rejected(self):
        self.verify()
        sums = Path(self.args.out) / "SHA256SUMS"
        sums.write_bytes(b"".join(sums.read_bytes().splitlines(True)[:3]))
        with self.assertRaisesRegex(release.Rejected, "exactly"):
            release.check_hashes(self.args.out, "my-app", "v1.2.0")

    def test_failures(self):
        for kwargs, message in (
            ({"code": 1}, "apksigner verify exited 1"),
            ({"certs": CERTS.replace(CERT, OTHER)}, "does not match"),
            ({"badge": badging(code=7, abis=("arm64-v8a",))}, "native code"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(release.Rejected, message):
                self.verify(**kwargs)

    def test_every_split_apk_is_checked(self):
        run = self.tool()

        def bad_x86(command):
            if command[0] == "aapt2" and Path(command[-1]).name == "app-x86_64-release.apk":
                return 0, badging(code=7, abis=("x86_64",)), ""
            return run(command)

        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(release.Rejected, "x86_64.*versionCode"):
            release.verify_apks(self.root, self.args, ("36.0.0", "apksigner", "aapt2"), run=bad_x86)

    def test_matching_but_synthetic_config(self):
        synthetic = ENV.replace(b"a" * 40, b"qa-synthetic-not-a-real-key")
        (self.root / ".env").write_bytes(synthetic)
        self.write_apks(synthetic)
        with self.assertRaisesRegex(release.Rejected, "synthetic"):
            self.verify()

    def test_missing_split_apk(self):
        (self.source / "app-x86_64-release.apk").unlink()
        with self.assertRaisesRegex(release.Rejected, "missing or empty"):
            self.verify()

    def test_bundled_config(self):
        self.write_apks(ENV.replace(b"a" * 40, b"b" * 40))
        with self.assertRaisesRegex(release.Rejected, "differs"):
            self.verify()
        self.write_apks(None)
        with self.assertRaisesRegex(release.Rejected, "differs"):
            self.verify()
        self.args.keys = ""
        self.verify()
        self.write_apks(ENV)
        with self.assertRaisesRegex(release.Rejected, "env-keys is empty"):
            self.verify()


class CommandLine(unittest.TestCase):
    def test_env_is_written_only_when_valid(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            os.chdir(directory)
            try:
                cases = (("", 1), (ENV.decode().replace("https", "http"), 1), (ENV.decode().rstrip("\n"), 0), (ENV.decode(), 0))
                for value, expected in cases:
                    with mock.patch.dict(os.environ, {"DOTENV": value}), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(release.main(["env", "--keys", " ".join(KEYS)]), expected)
                    self.assertEqual(Path(".env").exists(), expected == 0)
                self.assertEqual(Path(".env").read_bytes(), ENV)
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
