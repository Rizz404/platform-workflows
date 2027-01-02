import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import dotnet


# Shape recorded from "dotnet list package --vulnerable --include-transitive --format json", SDK 10.0.
def report(severity=None, kind="topLevelPackages", **extra):
    project = {"path": "src/App/App.csproj"}
    if severity:
        package = {"id": "Newtonsoft.Json", "resolvedVersion": "12.0.1", "vulnerabilities": [{"severity": severity, "advisoryurl": "https://example.test/GHSA"}]}
        project["frameworks"] = [{"framework": "net10.0", kind: [package]}]
    return json.dumps({"version": 1, "projects": [project], **extra})


class TestAudit(unittest.TestCase):
    def audit(self, stdout, code=0, stderr=""):
        out = io.StringIO()
        result = subprocess.CompletedProcess([], code, stdout, stderr)
        with mock.patch.object(dotnet.subprocess, "run", return_value=result), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return dotnet.audit("App.slnx"), out.getvalue()

    def test_high_and_critical_fail_for_direct_and_transitive_packages(self):
        for severity in ("High", "Critical", "Unheard-of"):
            for kind in ("topLevelPackages", "transitivePackages"):
                with self.subTest(severity=severity, kind=kind):
                    code, out = self.audit(report(severity, kind))
                    self.assertEqual(code, 1)
                    self.assertIn(f"Severity: {severity}", out)

    def test_lower_severities_pass_and_are_printed(self):
        for severity in ("Low", "Moderate"):
            with self.subTest(severity=severity):
                code, out = self.audit(report(severity))
                self.assertEqual(code, 0)
                self.assertIn(f"Severity: {severity}", out)

    def test_clean(self):
        self.assertEqual(self.audit(report())[0], 0)

    def test_problems_fail_unless_they_are_warnings(self):
        self.assertEqual(self.audit(report(problems=[{"level": "error", "text": "x"}]))[0], 1)
        self.assertEqual(self.audit(report(problems=[{"level": "warning", "text": "x"}]))[0], 0)

    def test_nothing_audited_fails(self):
        self.assertEqual(self.audit('{"version": 1, "projects": []}')[0], 1)

    def test_unreadable_report_is_an_error(self):
        for stdout in ("", "{}", "{not json"):
            with self.subTest(stdout=stdout), self.assertRaises((ValueError, KeyError)):
                self.audit(stdout)

    def test_command_failure_keeps_its_code_and_output(self):
        code, out = self.audit("", code=1, stderr="error: Connection refused")
        self.assertEqual(code, 1)
        self.assertIn("Connection refused", out)


class TestLockfiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write(self, path, text=""):
        full = os.path.join(self.dir.name, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as file:
            file.write(text)
        return full

    def check(self, solution):
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            return dotnet.lockfiles(solution), out.getvalue()

    def test_every_project_of_both_solution_formats_needs_a_lockfile(self):
        solutions = {
            "a.slnx": '<Solution><Folder Name="/src/"><Project Path="src/A/A.csproj" /></Folder><Project Path="B\\B.fsproj" /></Solution>',
            "a.sln": '\ufeffProject("{1}") = "A", "src\\A\\A.csproj", "{2}"\nEndProject\nProject("{3}") = "src", "src", "{4}"\nEndProject\nProject("{5}") = "B", "B\\B.fsproj", "{6}"\nEndProject\n',
        }
        for name, text in solutions.items():
            with self.subTest(solution=name):
                solution = self.write(name, text)
                lock = self.write("src/A/packages.lock.json")
                other = os.path.join(self.dir.name, "B", "packages.lock.json")
                if os.path.exists(other):
                    os.remove(other)
                code, out = self.check(solution)
                self.assertEqual(code, 1)
                self.assertIn("B.fsproj", out)
                self.assertNotIn("A.csproj", out)
                self.write("B/packages.lock.json")
                self.assertEqual(self.check(solution)[0], 0)
                os.remove(lock)
                self.assertEqual(self.check(solution)[0], 1)

    def test_solution_without_projects_fails(self):
        self.assertEqual(self.check(self.write("a.slnx", "<Solution />"))[0], 1)


if __name__ == "__main__":
    unittest.main()
