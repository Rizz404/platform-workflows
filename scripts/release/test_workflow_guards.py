"""Runs the shell guards of the workflows and check-nonroot.sh without Docker."""
import os, re, shutil, stat, subprocess, tempfile, textwrap, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent; WORKFLOWS=HERE.parents[1]/'.github'/'workflows'; BASH=shutil.which('bash')

def block(workflow,start):
    """The run: block that holds the line START."""
    found=[textwrap.dedent(b) for b in re.findall(r'run: \|\n((?:(?: {10,}.*)?\n)+)',(WORKFLOWS/workflow).read_text()+'\n') if start in b]
    assert len(found)==1,(workflow,start,len(found)); return found[0]

@unittest.skipUnless(BASH and os.name=='posix','needs a POSIX bash')
class TestGuards(unittest.TestCase):
    def run_(self,script,**env): return subprocess.run([BASH,'-e','-c',script],env={'PATH':os.environ['PATH']}|env,capture_output=True,text=True).returncode==0
    def test_private_release_guard(self):
        script=block('container-release-private.yaml','PRIVATE" != true')
        good=dict(PRIVATE='true',APPLICATION='ana-core',IMAGE_NAME='ghcr.io/rizz404/ana-core',GITHUB_REPOSITORY_OWNER='Rizz404')
        self.assertTrue(self.run_(script,**good))
        for change in ({'PRIVATE':'false'},{'PRIVATE':''},{'APPLICATION':''},{'APPLICATION':'Ana Core'},{'APPLICATION':'a--b'},{'IMAGE_NAME':'docker.io/rizz404/ana-core'},{'IMAGE_NAME':'ghcr.io/other/ana-core'},{'IMAGE_NAME':'ghcr.io/rizz404evil/x'}):
            with self.subTest(change=change): self.assertFalse(self.run_(script,**good|change))
    def test_delivery_policy(self):
        script=block('delivery.yaml','case "$POLICY"')
        for policy,evidence,flash,ok in (('ci-only','attestation','false',True),('manual','attestation','false',True),('automatic','attestation','true',True),('automatic','github-run','false',True),
                                         ('automatic','github-run','true',False),('automatic','none','false',False),('automatic','','false',False),('other','attestation','false',False)):
            with self.subTest(policy=policy,evidence=evidence,flash=flash): self.assertEqual(self.run_(script,POLICY=policy,EVIDENCE=evidence,FLASH=flash),ok)

@unittest.skipUnless(BASH and os.name=='posix','needs a POSIX bash')
class TestNonRoot(unittest.TestCase):
    def check(self,user,uids='65532\t65532\t65532\t65532',pid='42',status=True):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp); fake=tmp/'docker'
            fake.write_text('#!/bin/sh\ncase "$3" in *User*) printf "%s\\n" "$FAKE_USER";; *Pid*) echo "$FAKE_PID";; *) exit 1;; esac\n'); fake.chmod(fake.stat().st_mode|stat.S_IEXEC)
            (tmp/'42').mkdir()
            if status: (tmp/'42'/'status').write_text(f'Name:\tapp\nUid:\t{uids}\nGid:\t0\t0\t0\t0\n')
            env={'PATH':f'{tmp}:'+os.environ['PATH'],'PROC_ROOT':str(tmp),'FAKE_USER':user,'FAKE_PID':pid}
            return subprocess.run([BASH,str(HERE/'check-nonroot.sh'),'app'],env=env,capture_output=True).returncode==0
    def test_accepts_numeric_user(self):
        self.assertTrue(self.check('65532')); self.assertTrue(self.check('65532:65532'))
    def test_rejects_root_and_unknown_users(self):
        for user in ('','0','0:0','root','nonroot','00','065532','65532:','65532 0'):
            with self.subTest(user=user): self.assertFalse(self.check(user))
    def test_rejects_a_process_with_another_uid(self):
        for uids in ('0\t0\t0\t0','65532\t0\t65532\t65532','65532\t65532\t0\t65532','1000\t1000\t1000\t1000',''):
            with self.subTest(uids=uids): self.assertFalse(self.check('65532',uids))
    def test_rejects_a_stopped_container(self):
        self.assertFalse(self.check('65532',pid='0')); self.assertFalse(self.check('65532',status=False))
if __name__=='__main__': unittest.main()
