import contextlib, io, os, shutil, subprocess, tempfile, unittest
from unittest import mock

import plan
from plan import affects_app, app_changed, flash_release, requires_container

PATTERNS=r'["README\\.md","docs/.*"]'
JOB='Delivery / production / Deploy or recover'


class TestPlan(unittest.TestCase):
    def test_policy(self):
        patterns=[r'frontend/src/.*\.tsx',r'README\.md']
        for changes,expected in [([('M','frontend/src/App.tsx')],False),([('M','README.md')],False),([('A','frontend/src/App.tsx')],True),([('M','Dockerfile')],True),([('M','frontend/src/config/App.tsx')],True),([('M','frontend/src/App.tsx'),('M','frontend/package-lock.json')],True),([],True)]:
            with self.subTest(changes=changes): self.assertEqual(requires_container(changes,patterns),expected)
        broad=[r'.*']
        for name in ('bun.lock','bun.lockb','pnpm-lock.yaml','yarn.lock','.yarnrc.yml','backend/go.sum','backend/go.mod','api/build.gradle.kts','composer.lock','uv.lock','requirements-dev.txt','app/pubspec.lock','src/App.csproj','Directory.Packages.props','frontend/package-lock.json'):
            with self.subTest(dependency_file=name): self.assertTrue(requires_container([('M',name)],broad))
        self.assertFalse(requires_container([('M','frontend/src/lock.ts')],broad))
        self.assertTrue(requires_container([('M','README.md')],patterns,True))
        self.assertTrue(requires_container([('M','README.md')],[]))

    def test_build_files_are_never_skippable(self):
        for path in ('.github/workflows/ci.yaml','Dockerfile','web/Dockerfile.dev','api.Dockerfile','.dockerignore','docs/.gitignore','.gitattributes','compose.production.yaml','docker-compose.yml','go.sum','docs/package.json'):
            with self.subTest(path=path): self.assertTrue(affects_app([('100644','100644','M',path)],['.*']))

    def test_only_plain_files_are_skippable(self):
        for old,new,status in [('100644','100755','M'),('100644','120000','T'),('000000','120000','A'),('000000','160000','A'),('160000','160000','M'),('120000','000000','D')]:
            with self.subTest(old=old,new=new,status=status): self.assertTrue(affects_app([(old,new,status,'docs/x')],['.*']))


class Repo(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree,self.dir,ignore_errors=True)
        self.git('init','-q','-b','main')
        self.base=self.commit({'main.go':'package main\n','README.md':'one\n','docs/a.md':'a\n'})
        # Newest first, as the API returns them: (sha, jobs).
        self.runs=[]
        self.deployed(self.base)

    def git(self,*args):
        env=dict(os.environ,GIT_AUTHOR_NAME='t',GIT_AUTHOR_EMAIL='t@t',GIT_COMMITTER_NAME='t',GIT_COMMITTER_EMAIL='t@t')
        return subprocess.check_output(['git','-c','core.autocrlf=false','-c','commit.gpgsign=false',*args],cwd=self.dir,env=env,text=True).strip()

    def commit(self,files):
        for path,text in files.items():
            full=os.path.join(self.dir,path)
            if text is None: os.remove(full); continue
            os.makedirs(os.path.dirname(full),exist_ok=True)
            with open(full,'w',newline='\n') as f: f.write(text)
        self.git('add','-A')
        self.git('commit','-q','--allow-empty','-m','c')
        return self.git('rev-parse','HEAD')

    def run_record(self,sha,production):
        self.runs.insert(0,(sha,[{'name':'Backend / Go CI','conclusion':'success'},{'name':JOB,'conclusion':production}]))

    def deployed(self,sha): self.run_record(sha,'success')

    def api(self,path):
        if '/workflows/ci.yaml/runs?' in path:
            return {'workflow_runs':[{'id':i,'head_sha':sha} for i,(sha,_) in enumerate(self.runs)]}
        return {'jobs':self.runs[int(path.split('/runs/')[1].split('/')[0])][1]}

    def env(self,event='push',**extra):
        env={'FORCE_FULL':'false','NON_APP_PATHS':PATTERNS,'GITHUB_EVENT_NAME':event,'GITHUB_REF':'refs/heads/main','GITHUB_RUN_ATTEMPT':'1','GITHUB_REPOSITORY':'o/r','GITHUB_WORKFLOW_REF':'o/r/.github/workflows/ci.yaml@refs/heads/main','BASELINE_JOB':JOB}
        env.update(extra)
        return env

    def changed(self,**extra): return app_changed(self.dir,self.env(**extra),self.api)


class TestPush(Repo):
    def test_added_deleted_and_renamed_documents_are_skipped(self):
        self.commit({'docs/new.md':'new\n'})
        self.commit({'docs/a.md':None})
        self.commit({'docs/new.md':None,'docs/renamed.md':'new\n'})
        self.assertFalse(self.changed())

    def test_rename_out_of_the_allowlist_runs_everything(self):
        self.commit({'docs/a.md':None,'a.go':'a\n'})
        self.assertTrue(self.changed())

    def test_mixed_commit_runs_everything(self):
        self.commit({'README.md':'two\n','main.go':'package main // two\n'})
        self.assertTrue(self.changed())

    def test_failed_release_followed_by_a_document(self):
        self.run_record(self.commit({'main.go':'package main // two\n'}),'failure')
        self.commit({'README.md':'two\n'})
        self.assertTrue(self.changed())

    def test_reverted_app_commit_runs_everything(self):
        self.commit({'main.go':'package main // two\n'})
        self.commit({'main.go':'package main\n'})
        self.assertTrue(self.changed())

    def test_skipped_delivery_is_not_a_baseline(self):
        self.commit({'main.go':'package main // two\n'})
        self.run_record(self.commit({'README.md':'two\n'}),'skipped')
        self.assertTrue(self.changed())

    def test_missing_baseline_is_an_error(self):
        self.commit({'README.md':'two\n'})
        self.runs=[]
        with self.assertRaises(ValueError): self.changed()

    def test_baseline_outside_the_history_is_ignored(self):
        self.commit({'README.md':'two\n'})
        self.runs=[]
        self.deployed('f'*40)
        with self.assertRaises(ValueError): self.changed()

    def test_after_a_rollback_a_document_does_not_redeploy(self):
        # A rollback is another workflow, so the last delivering ci.yaml run stays the baseline.
        self.deployed(self.commit({'main.go':'package main // bad\n'}))
        self.commit({'README.md':'two\n'})
        self.assertFalse(self.changed())

    def test_rerun_runs_everything(self):
        self.commit({'README.md':'two\n'})
        self.assertTrue(self.changed(GITHUB_RUN_ATTEMPT='2'))

    def test_force_full_and_empty_policy_run_everything(self):
        self.commit({'README.md':'two\n'})
        self.assertTrue(self.changed(FORCE_FULL='true'))
        self.assertTrue(self.changed(NON_APP_PATHS='[]'))

    def test_custom_baseline_job(self):
        self.commit({'README.md':'two\n'})
        self.assertFalse(self.changed(BASELINE_JOB='Backend / Go CI'))


class TestFlash(Repo):
    def setUp(self):
        super().setUp()
        self.labels=['flash']

    def api(self,path):
        if path.endswith('/pulls'):
            return [{'merged_at':'t','merge_commit_sha':path.split('/')[-2],'base':{'ref':'main'},'labels':[{'name':n} for n in self.labels]}]
        return super().api(path)

    def flash(self,**extra): return flash_release(self.dir,self.env(**{'FLASH_LABEL':'flash',**extra}),self.api)

    def test_labelled_merge(self):
        self.commit({'main.go':'package main // two\n'})
        self.assertTrue(self.flash())

    def test_needs_the_label_and_the_opt_in(self):
        self.commit({'main.go':'package main // two\n'})
        self.assertFalse(self.flash(FLASH_LABEL=''))
        self.assertFalse(self.flash(FORCE_FULL='true'))
        self.labels=['bug']
        self.assertFalse(self.flash())

    def test_only_the_first_push_run(self):
        self.commit({'main.go':'package main // two\n'})
        for extra in ({'GITHUB_RUN_ATTEMPT':'2'},{'GITHUB_REF':'refs/heads/x'},{'event':'pull_request'},{'event':'workflow_dispatch'}):
            with self.subTest(extra=extra): self.assertFalse(self.flash(**extra))

    def test_merge_commit_must_be_the_head(self):
        self.commit({'main.go':'package main // two\n'})
        with mock.patch.object(self,'api',lambda path: [{'merged_at':'t','merge_commit_sha':self.base,'base':{'ref':'main'},'labels':[{'name':'flash'}]}]):
            self.assertFalse(self.flash())

    def test_migrations_take_the_normal_path(self):
        for path in ('db/migrations/2_x.sql','database/migrations/x.php','src/main/resources/db/migration/V2__x.sql','prisma/schema.prisma','seed.SQL'):
            with self.subTest(path=path):
                self.deployed(self.git('rev-parse','HEAD'))
                self.commit({path:'x\n'})
                with contextlib.redirect_stdout(io.StringIO()): self.assertFalse(self.flash())

    def test_earlier_unreleased_change_takes_the_normal_path(self):
        self.run_record(self.commit({'main.go':'package main // two\n'}),'failure')
        self.commit({'main.go':'package main // three\n'})
        with contextlib.redirect_stdout(io.StringIO()): self.assertFalse(self.flash())

    def test_earlier_unreleased_document_is_fine(self):
        self.run_record(self.commit({'README.md':'two\n'}),'skipped')
        self.commit({'main.go':'package main // three\n'})
        self.assertTrue(self.flash())


class TestPullRequest(Repo):
    def merge(self,files):
        self.git('switch','-qc','feature')
        self.commit(files)
        self.git('switch','-q','main')
        self.git('merge','-q','--no-ff','-m','m','feature')

    def test_documents_only(self):
        self.merge({'docs/a.md':None,'docs/new.md':'n\n','README.md':'two\n'})
        self.assertFalse(self.changed(event='pull_request'))

    def test_mixed(self):
        self.merge({'README.md':'two\n','main.go':'package main // two\n'})
        self.assertTrue(self.changed(event='pull_request'))


class TestMain(Repo):
    def outputs(self,**extra):
        out=os.path.join(self.dir,'.git','out')
        with mock.patch.dict(os.environ,self.env(GITHUB_OUTPUT=out,FAST_PATHS='[]',**extra)),mock.patch.object(plan.sys,'argv',['plan.py',self.dir]),mock.patch.object(plan.subprocess,'check_output',self.check_output),contextlib.redirect_stdout(io.StringIO()):
            plan.main()
        with open(out) as f: return f.read()

    def setUp(self):
        super().setUp()
        self.real=subprocess.check_output
        self.commit({'README.md':'two\n'})

    def check_output(self,args,**kwargs):
        if args[0]=='gh': raise subprocess.CalledProcessError(1,args)
        return self.real(args,**kwargs)

    def test_api_failure_runs_everything(self):
        self.assertEqual(self.outputs(FLASH_LABEL='flash'),'required=true\napp_changed=true\nflash=false\n')

    def test_invalid_json_runs_everything(self):
        self.assertEqual(self.outputs(NON_APP_PATHS=r'["README\.md"]'),'required=true\napp_changed=true\nflash=false\n')


if __name__=='__main__': unittest.main()
