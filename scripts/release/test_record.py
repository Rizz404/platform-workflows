
import json
import subprocess
import unittest
from unittest.mock import Mock, patch

import record
from record import wait_for_record_merge


class RecordMergeTests(unittest.TestCase):

    def setUp(self):
        self.url = 'https://example.com/pull/1'
        self.branch = 'bot/deploy-example-production'
        self.git = Mock(return_value='head-a')
        self.gh = Mock()

    def state(self, merge_state, head='head-a'):
        return json.dumps({
            'state': 'OPEN',
            'mergeStateStatus': merge_state,
            'headRefOid': head
        })

    @patch('record.time.sleep')
    def test_clean_pr_merges(self, sleep):
        self.gh.side_effect = [
            self.state('CLEAN'),
            '',
            json.dumps({'state': 'MERGED'})
        ]

        wait_for_record_merge(
            self.git, self.gh, self.url, self.branch
        )

        self.gh.assert_any_call(
            'pr', 'merge', self.url,
            '--squash',
            '--match-head-commit', 'head-a'
        )

    @patch('record.time.sleep')
    def test_merge_rejection_rebases_and_retries(self, sleep):
        self.gh.side_effect = [
            self.state('CLEAN'),
            subprocess.CalledProcessError(1, ['gh', 'pr', 'merge']),
            self.state('BEHIND'),
            self.state('CLEAN', 'head-b'),
            '',
            json.dumps({'state': 'MERGED'})
        ]

        def git_command(*args):
            if args == ('rev-parse', 'HEAD'):
                if self.git.rebased:
                    return 'head-b'
                return 'head-a'

            if args == ('rebase', 'origin/main'):
                self.git.rebased = True

            return ''

        self.git.rebased = False
        self.git.side_effect = git_command

        wait_for_record_merge(
            self.git, self.gh, self.url, self.branch
        )

        self.git.assert_any_call('fetch', 'origin', 'main')
        self.git.assert_any_call('rebase', 'origin/main')
        self.git.assert_any_call(
            'push',
            f'--force-with-lease=refs/heads/{self.branch}:head-a',
            'origin',
            f'HEAD:refs/heads/{self.branch}'
        )
        self.gh.assert_any_call(
            'pr', 'merge', self.url,
            '--squash',
            '--match-head-commit', 'head-b'
        )

    def test_unexpected_head_is_rejected(self):
        self.gh.return_value = self.state(
            'CLEAN', 'unexpected-head'
        )

        with self.assertRaisesRegex(
            RuntimeError, 'head changed unexpectedly'
        ):
            wait_for_record_merge(
                self.git, self.gh, self.url, self.branch
            )

    @patch('record.time.sleep')
    @patch('record.time.monotonic', side_effect=[0, 0, 601])
    def test_permanent_rejection_times_out(self, monotonic, sleep):
        self.gh.side_effect = [
            self.state('CLEAN'),
            subprocess.CalledProcessError(1, ['gh', 'pr', 'merge'])
        ]

        with self.assertRaisesRegex(RuntimeError, 'timeout'):
            wait_for_record_merge(
                self.git, self.gh, self.url, self.branch
            )

    def test_already_merged_is_success(self):
        self.gh.return_value = json.dumps({'state': 'MERGED'})

        wait_for_record_merge(
            self.git, self.gh, self.url, self.branch
        )

        self.git.assert_not_called()


class RecordEvidenceTests(unittest.TestCase):
    release = dict(schema_version=2, application='core', repository='o/r', source_sha='a'*40, source_ref='refs/heads/main',
                   image='ghcr.io/o/core@sha256:'+'b'*64, run_id='1', run_attempt='1', provenance={'type': 'github-run'})

    def main(self, **env):
        evidence = dict(schema_version=1, status='verified', application='core', environment='staging', release=self.release, sequence=1)
        base = dict(EVIDENCE=json.dumps(evidence), SOURCE_REPO='o/r', CD_APPLICATION='core', CD_IMAGE_REPOSITORY='ghcr.io/o/core',
                    CD_INFRA_OWNER='o', CD_INFRA_REPOSITORY='infra', CD_BOT_LOGIN='b[bot]', RELEASE_EVIDENCE='github-run')
        with patch.dict('os.environ', base | env), patch('record.run', side_effect=ConnectionError) as self.run_command:
            record.main()

    def test_matching_evidence_reaches_the_infrastructure_repository(self):
        with self.assertRaises(ConnectionError):
            self.main()

    def test_other_application_or_kind_is_refused_first(self):
        for env in ({'CD_APPLICATION': 'scout'}, {'CD_IMAGE_REPOSITORY': 'ghcr.io/o/scout'}, {'RELEASE_EVIDENCE': 'attestation'}, {'SOURCE_REPO': 'o/other'}):
            with self.subTest(env=env), self.assertRaises((RuntimeError, ValueError)):
                self.main(**env)
            self.run_command.assert_not_called()


if __name__ == '__main__':
    unittest.main()
