"""Runs the shell script of ci-gate.yaml against the results a caller can pass."""
import os, shutil, subprocess, textwrap, unittest

GATE=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','.github','workflows','ci-gate.yaml')
BASH=shutil.which('bash')


@unittest.skipUnless(BASH and shutil.which('jq') and os.name=='posix','needs a POSIX bash and jq')
class TestGate(unittest.TestCase):
    def passes(self,event='push',languages='["success"]',security='success',plan='success',required='true',container='success',app='true'):
        with open(GATE,encoding='utf-8') as f: script=textwrap.dedent(f.read().split('        run: |\n')[1])
        env=dict(os.environ,GITHUB_EVENT_NAME=event,LANGUAGES=languages,SECURITY=security,PLAN=plan,REQUIRED=required,CONTAINER=container,APP_CHANGED=app)
        return subprocess.run([BASH,'-c',script],env=env,capture_output=True).returncode==0

    def test_non_app_skips_tests_and_container(self):
        for event in ('push','pull_request'):
            self.assertTrue(self.passes(event=event,languages='["skipped","skipped"]',container='skipped',app='false'))

    def test_non_app_still_needs_plan_and_security(self):
        skipped=dict(languages='["skipped"]',container='skipped',app='false')
        for bad in (dict(plan='failure'),dict(plan='skipped'),dict(security='failure'),dict(security='skipped'),dict(languages='["failure"]'),dict(languages='[]'),dict(container='failure'),dict(container='cancelled')):
            with self.subTest(**bad): self.assertFalse(self.passes(**{**skipped,**bad}))

    def test_skips_are_rejected_unless_app_changed_is_false(self):
        for app in ('true','','False'):
            with self.subTest(app=app):
                self.assertFalse(self.passes(languages='["skipped"]',app=app))
                self.assertFalse(self.passes(container='skipped',app=app))

    def test_callers_without_a_plan_on_main(self):
        self.assertTrue(self.passes(plan='skipped',app=''))
        self.assertFalse(self.passes(plan='skipped',container='skipped',app=''))

    def test_main_with_a_plan(self):
        self.assertTrue(self.passes())
        self.assertFalse(self.passes(plan='failure',app=''))
        self.assertFalse(self.passes(plan='success',app=''))

    def test_repository_without_a_container(self):
        for event,plan in (('push','success'),('push','skipped'),('pull_request','success')):
            for container in ('','skipped'):
                with self.subTest(event=event,plan=plan,container=container):
                    self.assertTrue(self.passes(event=event,plan=plan,required='none',container=container,app='' if plan=='skipped' else 'true'))
        for event in ('push','pull_request'):
            self.assertTrue(self.passes(event=event,languages='["skipped"]',required='none',container='',app='false'))

    def test_no_container_rejects_a_container_result(self):
        for event in ('push','pull_request'):
            for app in ('true','false'):
                for container in ('success','failure','cancelled'):
                    with self.subTest(event=event,app=app,container=container):
                        self.assertFalse(self.passes(event=event,required='none',container=container,app=app))

    def test_no_container_still_needs_tests_security_and_plan(self):
        for event in ('push','pull_request'):
            for bad in (dict(languages='["failure"]'),dict(languages='["skipped"]'),dict(languages='[]'),dict(security='failure'),dict(plan='failure')):
                with self.subTest(event=event,**bad): self.assertFalse(self.passes(event=event,required='none',container='',**bad))

    def test_only_the_exact_value_allows_a_missing_container(self):
        for required in ('','None','NONE','no','false','true'):
            with self.subTest(required=required):
                self.assertFalse(self.passes(required=required,container=''))
                self.assertFalse(self.passes(required=required,container='skipped'))
                self.assertFalse(self.passes(event='pull_request',required=required,container=''))

    def test_pull_request(self):
        self.assertTrue(self.passes(event='pull_request',required='false',container='skipped'))
        self.assertFalse(self.passes(event='pull_request',required='true',container='skipped'))
        self.assertFalse(self.passes(event='pull_request',plan='skipped'))


if __name__=='__main__': unittest.main()
