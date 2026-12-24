import os
import shutil
import stat
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ssh-request.sh")
BASH = shutil.which("bash")

# Fake ssh: plays one scripted outcome per call ("code|stdout|stderr" lines) and logs each call.
FAKE_SSH = """#!/usr/bin/env bash
dir=$(dirname "$0")
n=$(( $(cat "$dir/calls" 2>/dev/null || echo 0) + 1 ))
echo "$n" > "$dir/calls"
cat > "$dir/stdin-$n"
line=$(sed -n "${n}p" "$dir/plan")
IFS='|' read -r code out err <<< "$line"
[ -z "$out" ] || printf '%s' "$out"
[ -z "$err" ] || printf '%s\\n' "$err" >&2
exit "$code"
"""

REFUSED = "ssh: connect to host 10.0.0.1 port 22: Connection timed out"


@unittest.skipUnless(BASH and os.name == "posix", "needs a POSIX bash")
class TestSshRequest(unittest.TestCase):
    def run_script(self, plan):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        fake = os.path.join(tmp, "ssh")
        with open(fake, "w") as file:
            file.write(FAKE_SSH)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        with open(os.path.join(tmp, "plan"), "w") as file:
            file.write("\n".join(plan) + "\n")
        request = os.path.join(tmp, "request")
        result = os.path.join(tmp, "result")
        open(result, "w").close()
        with open(request, "w") as file:
            file.write('{"operation":"stage"}')
        env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"], SSH_RETRY_DELAYS="0 0")
        proc = subprocess.run([BASH, SCRIPT, request, result, "--", "-T", "host"], env=env, capture_output=True, text=True)
        def read(name):
            with open(os.path.join(tmp, name)) as file:
                return file.read()

        calls = int(read("calls"))
        return proc, calls, read("result"), [read(f"stdin-{i}") for i in range(1, calls + 1)]

    def test_success_first_try(self):
        proc, calls, output, _ = self.run_script(['0|{"status":"verified"}|'])
        self.assertEqual((proc.returncode, calls, output), (0, 1, '{"status":"verified"}'))

    def test_retries_when_never_connected(self):
        proc, calls, output, stdins = self.run_script([f"255||{REFUSED}", '0|{"status":"verified"}|'])
        self.assertEqual((proc.returncode, calls, output), (0, 2, '{"status":"verified"}'))
        self.assertIn("retrying", proc.stdout)
        self.assertEqual(stdins, ['{"operation":"stage"}'] * 2)

    def test_gives_up_after_three_attempts(self):
        proc, calls, _, _ = self.run_script([f"255||{REFUSED}"] * 3)
        self.assertEqual((proc.returncode, calls), (255, 3))
        self.assertIn("::error title=Deployment host unreachable", proc.stdout)

    def test_no_retry_after_connection_drop(self):
        proc, calls, _, _ = self.run_script(["255||client_loop: send disconnect: Broken pipe", "0|ok|"])
        self.assertEqual((proc.returncode, calls), (255, 1))

    def test_no_retry_when_host_already_answered(self):
        proc, calls, _, _ = self.run_script([f'255|{{"status":"partial"}}|{REFUSED}', "0|ok|"])
        self.assertEqual((proc.returncode, calls), (255, 1))

    def test_no_retry_on_remote_failure(self):
        proc, calls, _, _ = self.run_script(['1|{"status":"rejected"}|operation not authorized', "0|ok|"])
        self.assertEqual((proc.returncode, calls), (1, 1))

    def test_no_retry_on_authentication_failure(self):
        proc, calls, _, _ = self.run_script(["255||platform-cd@10.0.0.1: Permission denied (publickey).", "0|ok|"])
        self.assertEqual((proc.returncode, calls), (255, 1))


if __name__ == "__main__":
    unittest.main()
