#!/usr/bin/env python3
"""Checks of ci-dotnet.yaml that the dotnet CLI does not enforce itself.

Usage: dotnet.py lockfiles|audit SOLUTION

lockfiles: a locked restore accepts a project without packages.lock.json, so require one per project.
audit: "dotnet list package --vulnerable" exits 0 with findings, so fail on them here.
"""
import json
import os
import re
import subprocess
import sys
from xml.etree import ElementTree

PROJECT = re.compile(r"\.(cs|fs|vb)proj$", re.IGNORECASE)
# Anything else, including a severity this script does not know, fails.
ALLOWED = ("low", "moderate")


def projects(solution):
    if solution.lower().endswith(".slnx"):
        paths = [node.get("Path", "") for node in ElementTree.parse(solution).iter("Project")]
    else:
        with open(solution, encoding="utf-8-sig") as file:
            paths = re.findall(r'^Project\("[^"]*"\)\s*=\s*"[^"]*",\s*"([^"]*)"', file.read(), re.MULTILINE)
    base = os.path.dirname(solution)
    return [os.path.join(base, path.replace("\\", "/")) for path in paths if PROJECT.search(path)]


def lockfiles(solution):
    found = projects(solution)
    if not found:
        print(f"No .NET projects found in {solution}", file=sys.stderr)
        return 1
    missing = [path for path in found if not os.path.isfile(os.path.join(os.path.dirname(path), "packages.lock.json"))]
    for path in missing:
        print(f"Missing packages.lock.json for {path}", file=sys.stderr)
    if missing:
        print("Set RestorePackagesWithLockFile to true in Directory.Build.props, run dotnet restore, and commit every packages.lock.json.", file=sys.stderr)
        return 1
    return 0


def findings(report):
    """Yields (line to print, fails) per vulnerability."""
    for project in report["projects"]:
        for framework in project.get("frameworks", []):
            for package in framework.get("topLevelPackages", []) + framework.get("transitivePackages", []):
                for item in package.get("vulnerabilities", []):
                    line = f"{project['path']}: {package['id']} {package['resolvedVersion']} Severity: {item['severity']} {item['advisoryurl']}"
                    yield line, item["severity"].lower() not in ALLOWED


def audit(solution):
    run = subprocess.run(
        ["dotnet", "list", solution, "package", "--vulnerable", "--include-transitive", "--format", "json"],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if run.returncode:
        # Printed unchanged so transient.py can tell an unreachable source from a real failure.
        print(run.stdout + run.stderr)
        return run.returncode
    report = json.loads(run.stdout[run.stdout.index("{") :])
    if not report["projects"]:
        print("The audit covered no projects", file=sys.stderr)
        return 1
    failed = False
    for problem in report.get("problems", []):
        print(f"{problem.get('level', 'error')}: {problem.get('text', '')}")
        failed = failed or problem.get("level") != "warning"
    for line, fails in findings(report):
        print(line)
        failed = failed or fails
    if not failed:
        print(f"No High or Critical vulnerabilities in {len(report['projects'])} project(s)")
    return 1 if failed else 0


def main(argv):
    if len(argv) != 2 or argv[0] not in ("lockfiles", "audit"):
        print(__doc__, file=sys.stderr)
        return 2
    return (lockfiles if argv[0] == "lockfiles" else audit)(argv[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
