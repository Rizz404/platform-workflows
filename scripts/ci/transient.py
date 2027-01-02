#!/usr/bin/env python3
"""Run a command, retrying and then skipping it only when a third-party service is unreachable.

Usage: transient.py --label NAME [--delays 30,60] [--attempt-timeout SECONDS]
                    [--on-unreachable skip|fail] -- COMMAND [ARGS...]

A failure counts as "unreachable" when the output matches a network error or an
attempt times out. Findings (for example audit results) and every other failure
keep the command's own exit code and are never retried or skipped. When retries
run out, "skip" exits 0 with a warning, "fail" exits 75 with an error annotation
and "code" exits 75 with only a notice (the caller decides what it means).
"""
import argparse
import os
import re
import signal
import subprocess
import sys
import threading
import time

# Exit code of --on-unreachable fail, so callers can tell "service down" from the command's own failures.
UNREACHABLE = 75

NETWORK = re.compile(
    "|".join(
        [
            r"\b(ETIMEDOUT|ECONNRESET|ECONNREFUSED|ECONNABORTED|ENOTFOUND|EAI_AGAIN|EHOSTUNREACH|ENETUNREACH|ERR_SOCKET_TIMEOUT)\b",
            r"i/o timeout|context deadline exceeded|Client\.Timeout|timeout exceeded|request canceled",
            r"TLS handshake timeout",
            r"no such host",
            # .NET on Linux words DNS failures and request timeouts differently.
            r"Name or service not known|Temporary failure in name resolution|Resource temporarily unavailable \([\w.-]+:\d+\)",
            r"has timed out after \d+ ?ms|timed out because no data was received",
            r"connection (refused|reset|timed out)",
            r"socket hang up",
            r"network (timeout|error)",
            r"unexpected EOF",
            r"server misbehaving",
            r"ConnectionRefused|ConnectionClosed|FailedToOpenSocket|ConnectionTimedOut",
            r"\b(429|50[0-4])\b[^\n]{0,60}(Too Many Requests|Internal Server Error|Bad Gateway|Service Unavailable|Gateway Time-?out)",
            r"\b(GET|POST|PUT|HEAD)\b[^\n]*\s-\s*(429|50[0-4])\b",
            r"(dial|read|write) tcp\b|forcibly closed|wsarecv|connection closed|broken pipe",
            r"\b(Too Many Requests|Bad Gateway|Service Unavailable|Gateway Time-?out)\b",
            r"TOOMANYREQUESTS",
            r"rate limit",
            r"unexpected status( code)? (429|5\d\d)",
            # Composer. It wraps long messages, so match the start of them; HTTP/2 has no reason phrase.
            r"curl error (5|6|7|16|18|28|35|52|55|56|92)\b",
            r"Could not resolve host",
            r"\(HTTP/[\d.]+ (429|5\d\d)\b",
        ]
    ),
    re.IGNORECASE,
)

# A tool that reports vulnerabilities did reach its service, whatever else it printed.
FINDINGS = re.compile(
    r"\b\d+ vulnerabilit(y|ies)\b|vulnerabilit(y|ies) found|# npm audit report|Vulnerability #\d+|\bSeverity:"
    r"|\b\d+ (ignored )?security vulnerability advisor(y|ies)\b|\bFound \d+ (ignored )?abandoned packages?\b",
    re.IGNORECASE,
)


def classify(output):
    if FINDINGS.search(output):
        return "findings"
    return "unreachable" if NETWORK.search(output) else "failed"


def attempt(cmd, timeout):
    posix = os.name == "posix"
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=posix,
    )
    lines = []

    def pump():
        for line in proc.stdout:
            lines.append(line)
            sys.stdout.write(line)
            sys.stdout.flush()

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        if posix:
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
        proc.wait()
    reader.join(timeout=5)
    return (1 if timed_out else proc.returncode), "".join(lines), timed_out


def summary(line):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(line + "\n")


def main(argv=None, sleep=time.sleep):
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        print("transient.py: missing '--' before the command", file=sys.stderr)
        return 2
    split = argv.index("--")
    cmd = argv[split + 1 :]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--delays", default="30,60", help="seconds to wait between attempts")
    parser.add_argument("--attempt-timeout", type=float, default=None)
    parser.add_argument("--on-unreachable", choices=("skip", "fail", "code"), default="skip")
    args = parser.parse_args(argv[:split])
    if not cmd:
        parser.error("missing command after '--'")
    delays = [float(value) for value in args.delays.split(",") if value]

    code = 1
    for index in range(len(delays) + 1):
        code, out, timed_out = attempt(cmd, args.attempt_timeout)
        if code == 0:
            return 0
        if not timed_out and classify(out) != "unreachable":
            return code
        if index < len(delays):
            print(f"::notice title={args.label}::unreachable on attempt {index + 1}, retrying in {delays[index]:g}s")
            sleep(delays[index])

    message = f"{args.label} was unreachable or timed out after {len(delays) + 1} attempts"
    if args.on_unreachable == "fail":
        print(f"::error title={args.label}::{message}")
        return UNREACHABLE
    if args.on_unreachable == "code":
        print(f"::notice title={args.label}::{message}")
        return UNREACHABLE
    print(f"::warning title={args.label} skipped::{message}; continuing without it")
    summary(f"- SKIPPED: {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
