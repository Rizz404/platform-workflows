#!/usr/bin/env python3
"""Fail-closed checks of release-flutter.yaml. Secret values are never printed.

Subcommands: version, env, apks, hashes, notes. Run from the directory that holds pubspec.yaml.
"""
import argparse
import hashlib
import ipaddress
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import zipfile
from pathlib import Path

TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")
PUBSPEC_VERSION = re.compile(r"version: ([0-9]+\.[0-9]+\.[0-9]+)\+([1-9][0-9]*)")

# (APK name suffix, Flutter's ABI multiplier of versionCode, native libraries inside)
ABIS = (
    ("universal", 0, ("arm64-v8a", "armeabi-v7a", "x86_64")),
    ("arm64-v8a", 2, ("arm64-v8a",)),
    ("armeabi-v7a", 1, ("armeabi-v7a",)),
    ("x86_64", 4, ("x86_64",)),
)

# Leaf signer only: public key, Source Stamp and key rotation (v3.1) lines never match.
LEAF = re.compile(
    r"(?:Signer #[0-9]+|(?:(?:V1|V2|V3\.0) )?Signer(?: #[0-9]+)?:) certificate SHA-256 digest: ([0-9a-f]{64})"
)

BUNDLED_ENV = "assets/flutter_assets/.env"
MARKERS = ("127.0.0.1", "localhost", "synthetic", "placeholder", "changeme", "not-a-secret")
RESERVED = ("localhost", "local", "localdomain", "internal", "test", "invalid", "example")
ANDROID = {21: "5.0", 23: "6.0", 24: "7.0", 26: "8.0", 28: "9", 29: "10", 30: "11", 31: "12", 33: "13"}


class Rejected(Exception):
    pass


def git(cwd, *args):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    if result.returncode:
        raise Rejected(f"git {' '.join(args)} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout.decode("utf-8")


def pubspec_version(text, where="pubspec.yaml"):
    lines = [line for line in text.splitlines() if line.startswith("version:")]
    match = PUBSPEC_VERSION.fullmatch(lines[0]) if len(lines) == 1 else None
    if not match:
        raise Rejected(f"{where} needs exactly one 'version: MAJOR.MINOR.PATCH+BUILD' line")
    return match.group(1), int(match.group(2))


def version_key(tag):
    match = TAG.fullmatch(tag)
    return tuple(map(int, match.groups())) if match else None


def other_tags(cwd, tag):
    return [name for name in git(cwd, "tag", "--list", "v*.*.*").split() if name != tag]


def previous_tag(cwd, tag):
    lower = [name for name in other_tags(cwd, tag) if version_key(name) and version_key(name) < version_key(tag)]
    return max(lower, key=version_key, default="")


def resolve_version(cwd, tag):
    """The tag, pubspec.yaml and the checkout must agree, and both version and build number must grow."""
    if not TAG.fullmatch(tag):
        raise Rejected(f"invalid version tag {tag!r}; expected vMAJOR.MINOR.PATCH")
    name, number = pubspec_version((Path(cwd) / "pubspec.yaml").read_text(encoding="utf-8"))
    if tag != "v" + name:
        raise Rejected(f"tag {tag} does not match pubspec version {name}+{number}")
    head = git(cwd, "rev-parse", "HEAD").strip()
    tagged = git(cwd, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").strip()
    if head != tagged:
        raise Rejected(f"checkout {head} is not tag {tag} ({tagged})")
    # Android refuses downgrades, so compare with every other release tag, not only ancestors.
    for other in other_tags(cwd, tag):
        _, other_number = pubspec_version(git(cwd, "show", f"{other}:./pubspec.yaml"), f"pubspec.yaml of {other}")
        if number <= other_number:
            raise Rejected(f"build number {number} must be greater than {other}'s {other_number}")
        if version_key(other) and version_key(tag) <= version_key(other):
            raise Rejected(f"version {name} must be greater than {other}")
    return {"build-name": name, "build-number": str(number), "commit": head}


def check_url(key, url):
    def reject(reason):
        raise Rejected(f"{key} {reason}")

    if not url.startswith("https://") or "\\" in url:
        reject("must be an https:// URL")
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        reject("is not a valid URL")
    if not host or "@" in parts.netloc or parts.query or parts.fragment or parts.path not in ("", "/") or port == 0:
        reject("must be https://host[:port][/] without userinfo, path, query or fragment")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.version == 6 and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            reject("host is not a public address")
        return
    labels = host.split(".")
    if (
        len(labels) < 2
        or not all(re.fullmatch(r"(?!-)[a-z0-9-]{1,63}(?<!-)", label) for label in labels)
        or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}", labels[-1])
    ):
        reject("host is not a public DNS name")
    if labels[-1] in RESERVED or ".".join(labels[-2:]) in ("example.com", "example.net", "example.org"):
        reject("host is a reserved or local name")


def check_env(raw, keys):
    """A production .env: exactly the expected keys, no synthetic or local values."""
    if not re.fullmatch(rb"(?:[\x21-\x7e]+\n)+", raw):
        raise Rejected("expected non-empty KEY=VALUE lines (printable ASCII, no spaces or CR, final newline)")
    pairs = [line.split("=", 1) for line in raw.decode("ascii").splitlines()]
    if any(len(pair) != 2 for pair in pairs):
        raise Rejected("every line must be KEY=VALUE")
    if sorted(key for key, _ in pairs) != sorted(keys):
        raise Rejected(f"expected exactly one line for each of: {' '.join(keys)}")
    for key, value in pairs:
        if not value:
            raise Rejected(f"{key} is empty")
        if any(marker in value.lower() for marker in MARKERS):
            raise Rejected(f"{key} contains a synthetic or local marker")
        if key.endswith("URL"):
            check_url(key, value)
        elif key.endswith("KEY") and not re.fullmatch(r"[A-Za-z0-9_.~+/=-]{20,}", value):
            raise Rejected(f"{key} is not a plausible key")


def check_signer(output, expected):
    if "\r" in output:
        raise Rejected("apksigner output has CR line endings")
    lines = output.split("\n")
    if lines.count("Number of signers: 1") != 1:
        raise Rejected("expected exactly one signer")
    digests = [
        line for line in lines
        if " certificate SHA-256 digest: " in line and not line.startswith("Source Stamp Signer")
    ]
    match = LEAF.fullmatch(digests[0]) if len(digests) == 1 else None
    if not match:
        raise Rejected(f"expected exactly one leaf signer certificate, got {len(digests)} digest line(s)")
    if match.group(1) != expected:
        raise Rejected(f"signer certificate {match.group(1)} does not match the expected {expected}")


def check_badging(output, package, code, name, min_sdk, abis):
    lines = output.replace("\r\n", "\n").split("\n")
    packages = [line for line in lines if line.startswith("package: ")]
    want = f"package: name='{package}' versionCode='{code}' versionName='{name}' "
    if len(packages) != 1 or not packages[0].startswith(want):
        raise Rejected(f"expected {want.strip()}, got {packages}")
    minimum = [line for line in lines if line.startswith("minSdkVersion:")]
    if minimum != [f"minSdkVersion:'{min_sdk}'"]:
        raise Rejected(f"minSdkVersion is not {min_sdk}: {minimum}")
    native = [line for line in lines if line.startswith("native-code:")]
    if (
        len(native) != 1
        or any(line.startswith("alt-native-code") for line in lines)
        or sorted(re.findall(r"'([^']*)'", native[0])) != sorted(abis)
    ):
        raise Rejected(f"expected native code {' '.join(abis)}, got {native}")


def bundled_env(apk):
    with zipfile.ZipFile(apk) as archive:
        return archive.read(BUNDLED_ENV) if BUNDLED_ENV in archive.namelist() else None


def run_tool(command):
    result = subprocess.run(command, capture_output=True)
    # Decoded from bytes so that CR line endings stay visible to check_signer.
    return result.returncode, result.stdout.decode(errors="replace"), result.stderr.decode(errors="replace")


def build_tools():
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if not sdk:
        raise Rejected("ANDROID_HOME is not set")
    versions = sorted(
        (Path(sdk) / "build-tools").iterdir(),
        key=lambda path: ([int(part) for part in re.findall(r"[0-9]+", path.name.split("-")[0])], "-" not in path.name),
    )
    tools = {tool: shutil.which(tool, path=str(versions[-1])) for tool in ("apksigner", "aapt2")}
    if not all(tools.values()):
        raise Rejected(f"apksigner or aapt2 is missing in build-tools {versions[-1].name}")
    return versions[-1].name, tools["apksigner"], tools["aapt2"]


def sha256(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def apk_names(app, tag):
    return [f"{app}-{tag}-{abi}.apk" for abi, _, _ in ABIS]


def verify_apks(cwd, args, tools, run=run_tool):
    """Every APK, then the checksums and manifest of exactly the verified files."""
    tools_version, apksigner, aapt2 = tools
    keys = args.keys.split()
    source = Path(cwd) / "build/app/outputs/flutter-apk"
    expected_env = (Path(cwd) / ".env").read_bytes() if keys else None
    out = Path(args.out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for (abi, multiplier, abis), name in zip(ABIS, apk_names(args.app_name, args.tag)):
        apk = source / ("app-release.apk" if abi == "universal" else f"app-{abi}-release.apk")
        if not apk.is_file() or not apk.stat().st_size:
            raise Rejected(f"{apk.name} is missing or empty")
        code, certs, errors = run([apksigner, "verify", "--verbose", "--print-certs", str(apk)])
        # Public certificate data, printed before any check so a failure is not opaque.
        print(f"== {name}: apksigner exited {code}\n{certs}{errors}", flush=True)
        try:
            if code:
                raise Rejected(f"apksigner verify exited {code}")
            check_signer(certs, args.cert)
            code, badging, errors = run([aapt2, "dump", "badging", str(apk)])
            if code:
                raise Rejected(f"aapt2 exited {code}: {errors.strip()}")
            version_code = multiplier * 1000 + args.build_number
            check_badging(badging, args.package, version_code, args.build_name, args.min_sdk, abis)
            packaged = bundled_env(apk)
            if keys:
                if packaged != expected_env:
                    raise Rejected("the bundled .env differs from the production build config")
                check_env(packaged, keys)
            elif packaged is not None:
                raise Rejected(f"bundles {BUNDLED_ENV} but env-keys is empty")
        except Rejected as error:
            raise Rejected(f"{name}: {error}") from error
        shutil.copyfile(apk, out / name)
        (out / f"apksigner-print-certs-{abi}.txt").write_text(certs, encoding="utf-8", newline="\n")
        print(f"{name}: verified, versionCode {version_code}")
    sums = "".join(f"{sha256(out / name)} *{name}\n" for name in apk_names(args.app_name, args.tag))
    (out / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    manifest = {
        "version": args.tag,
        "version_name": args.build_name,
        "build_number": args.build_number,
        "package": args.package,
        "min_sdk": args.min_sdk,
        "repository": os.environ.get("GITHUB_REPOSITORY", ""),
        "commit": os.environ.get("GITHUB_SHA", ""),
        "tag_commit": git(cwd, "rev-parse", "HEAD").strip(),
        "run_id": os.environ.get("GITHUB_RUN_ID", ""),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", ""),
        "flutter": os.environ.get("FLUTTER_VERSION", ""),
        "signer_cert_sha256": args.cert,
        "apksigner_build_tools": tools_version,
    }
    text = "".join(f"{key}={value}\n" for key, value in manifest.items())
    (out / "release-manifest.txt").write_text(text, encoding="utf-8", newline="\n")
    print(sums + text, end="")


def check_hashes(directory, app, tag):
    """SHA256SUMS must list exactly the four APKs of this release, and they must match."""
    names = apk_names(app, tag)
    lines = (Path(directory) / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    listed = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64}) \*(.+)", line)
        if not match:
            raise Rejected(f"malformed SHA256SUMS line: {line!r}")
        listed[match.group(2)] = match.group(1)
    if len(lines) != len(names) or sorted(listed) != sorted(names):
        raise Rejected(f"SHA256SUMS must list exactly: {' '.join(names)}")
    for name, digest in listed.items():
        if sha256(Path(directory) / name) != digest:
            raise Rejected(f"checksum of {name} does not match")


def release_notes(cwd, args):
    previous = previous_tag(cwd, args.tag)
    subjects = git(cwd, "log", f"{previous}..HEAD" if previous else "HEAD", "--pretty=format:%s").splitlines()
    text = "## What's Changed\n\n"
    for kind, title in (("feat", "Features"), ("fix", "Bug Fixes"), ("perf", "Performance"), ("refactor", "Refactoring")):
        entries = [
            match.group(1) for subject in subjects
            if (match := re.fullmatch(rf"{kind}(?:\([^)]*\))?!?: (.*)", subject))
        ]
        if entries:
            text += f"### {title}\n" + "".join(f"- {entry}\n" for entry in entries) + "\n"
    universal, arm64, armeabi, x86_64 = apk_names(args.app_name, args.tag)
    size = {name: (Path(args.dir) / name).stat().st_size // 1048576 for name in (universal, arm64)}
    android = f"Android {ANDROID[args.min_sdk]} (API {args.min_sdk})" if args.min_sdk in ANDROID else f"Android API {args.min_sdk}"
    return text + f"""---

## Download

| APK | Architecture | Recommended for |
|-----|--------------|-----------------|
| `{universal}` | Universal | All devices (larger file) |
| `{arm64}` | arm64-v8a | Most modern Android phones |
| `{armeabi}` | armeabi-v7a | Older Android phones |
| `{x86_64}` | x86_64 | Emulators and x86 devices |

SHA-256 checksums are in `SHA256SUMS`. Signer certificate SHA-256: `{args.cert}`

## Requirements

- {android} or higher
- About {size[universal]} MB download (universal) or {size[arm64]} MB (arm64-v8a)
"""


def write_outputs(values):
    for key, value in values.items():
        print(f"{key}={value}")
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("".join(f"{key}={value}\n" for key, value in values.items()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version").add_argument("--tag", required=True)
    commands.add_parser("env").add_argument("--keys", required=True)
    apks = commands.add_parser("apks")
    for option in ("--tag", "--build-name", "--app-name", "--package", "--cert", "--out"):
        apks.add_argument(option, required=True)
    apks.add_argument("--build-number", type=int, required=True)
    apks.add_argument("--min-sdk", type=int, required=True)
    apks.add_argument("--keys", default="")
    hashes = commands.add_parser("hashes")
    for option in ("--tag", "--app-name", "--dir"):
        hashes.add_argument(option, required=True)
    notes = commands.add_parser("notes")
    for option in ("--tag", "--app-name", "--cert", "--dir", "--out"):
        notes.add_argument(option, required=True)
    notes.add_argument("--min-sdk", type=int, required=True)
    args = parser.parse_args(argv)
    cwd = Path.cwd()
    try:
        if args.command == "version":
            write_outputs(resolve_version(cwd, args.tag))
        elif args.command == "env":
            # A composed secret may or may not keep its final newline.
            raw = os.environ.get("DOTENV", "").rstrip("\n").encode("utf-8", "surrogateescape") + b"\n"
            # Validated before any production .env exists.
            check_env(raw, args.keys.split())
            with open(os.open(cwd / ".env", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as file:
                file.write(raw)
        elif args.command == "apks":
            verify_apks(cwd, args, build_tools())
        elif args.command == "hashes":
            check_hashes(args.dir, args.app_name, args.tag)
        else:
            Path(args.out).write_text(release_notes(cwd, args), encoding="utf-8", newline="\n")
    except Rejected as error:
        print(f"::error title=Flutter release {args.command}::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
