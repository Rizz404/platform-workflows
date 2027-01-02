"""Release evidence of private repositories: a GitHub run instead of an attestation."""
import copy, io, json, os, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import release, verify

REPO='Example-Org/trading'; IMAGE='ghcr.io/example-org/core'; OTHER='ghcr.io/example-org/scout'; SHA='a'*40; SIGNER='c'*40
GOOD=dict(schema_version=2,application='core',repository=REPO,source_sha=SHA,source_ref='refs/heads/main',image=IMAGE+'@sha256:'+'b'*64,run_id='12',run_attempt='1',provenance={'type':'github-run'})
ATTESTED={k:v for k,v in GOOD.items() if k!='application'}|{'schema_version':1,'provenance':{'attestation_id':'7'}}
JOBS=['Checks','Core / core / Build / Container Build & Security','Core / core / Release metadata']
TRUSTED='Rizz404/platform-workflows/.github/workflows/container-release-private.yaml'

class TestMetadata(unittest.TestCase):
    def check(self,d,repo=REPO,image=IMAGE,application='core',evidence='github-run'): return release.validate(d,repo,image,application,evidence)
    def test_valid(self): self.assertEqual(self.check(GOOD),GOOD)
    def test_neither_kind_replaces_the_other(self):
        for d,evidence in ((GOOD,'attestation'),(ATTESTED,'github-run'),(GOOD,'any'),(GOOD,None),(GOOD,True),(GOOD,'')):
            with self.subTest(version=d['schema_version'],evidence=evidence), self.assertRaises(ValueError): self.check(d,evidence=evidence)
        with self.assertRaises(ValueError): release.validate(GOOD,REPO,IMAGE)
    def test_other_application(self):
        scout=GOOD|{'application':'scout','image':OTHER+'@sha256:'+'b'*64}
        self.assertEqual(self.check(scout,image=OTHER,application='scout'),scout)
        for d,image,application in ((scout,IMAGE,'core'),(scout,OTHER,'core'),(GOOD,IMAGE,'scout'),(GOOD|{'application':'scout'},IMAGE,'core'),(GOOD|{'image':scout['image']},IMAGE,'core'),(GOOD,IMAGE,'')):
            with self.subTest(application=application), self.assertRaises(ValueError): self.check(d,image=image,application=application)
    def test_registry_and_owner(self):
        for image in ('docker.io/example-org/core','ghcr.io/other-org/core','ghcr.io.evil.test/example-org/core','ghcr.io/example-org/','ghcr.io/example-org/../core'):
            with self.subTest(image=image), self.assertRaises(ValueError): self.check(GOOD|{'image':image+'@sha256:'+'b'*64},image=image)
    def test_malformed(self):
        for key,value in (('image',IMAGE+':latest'),('image',IMAGE+'@sha256:'+'b'*63),('image',IMAGE+'@sha256:'+'B'*64),('image',IMAGE+'@sha512:'+'b'*64),('image',IMAGE+'@sha256:'+'b'*64+'\n'),
                          ('provenance',{}),('provenance',{'attestation_id':'7'}),('provenance',{'type':'github-run','attestation_id':'7'}),('application',None),('application','Core'),('schema_version',True),('schema_version','2')):
            with self.subTest(key=key,value=value), self.assertRaises(ValueError): self.check(GOOD|{key:value})
        for d in (None,[],GOOD|{'extra':1},{k:v for k,v in GOOD.items() if k!='application'}):
            with self.assertRaises(ValueError): self.check(d)

class TestGenerate(unittest.TestCase):
    def generate(self,**env):
        with tempfile.TemporaryDirectory() as tmp:
            base=dict(GITHUB_EVENT_NAME='push',GITHUB_REPOSITORY=REPO,GITHUB_SHA=SHA,GITHUB_REF='refs/heads/main',GITHUB_RUN_ID='12',GITHUB_RUN_ATTEMPT='1',GITHUB_OUTPUT=str(Path(tmp)/'out'))
            old=os.getcwd(); os.chdir(tmp)
            try:
                with patch.dict(os.environ,base|env,clear=True): release.generate()
                return Path('release-metadata.json').read_text()
            finally: os.chdir(old)
    PRIVATE=dict(RELEASE_EVIDENCE='github-run',REPOSITORY_PRIVATE='true',APPLICATION='core',IMAGE_REPO=IMAGE,IMAGE_REF=GOOD['image'])
    def test_private(self): self.assertEqual(json.loads(self.generate(**self.PRIVATE)),GOOD)
    def test_public_repository_is_refused(self):
        for private in ('false','','True'):
            with self.subTest(private=private), self.assertRaisesRegex(ValueError,'private'): self.generate(**self.PRIVATE|{'REPOSITORY_PRIVATE':private})
    def test_attested_output_is_unchanged(self):
        self.assertEqual(self.generate(IMAGE_REPO='docker.io/o/app',IMAGE_REF='docker.io/o/app@sha256:'+'b'*64,ATTESTATION_ID='7'),
            '{"schema_version":1,"repository":"Example-Org/trading","source_sha":"'+SHA+'","source_ref":"refs/heads/main","image":"docker.io/o/app@sha256:'+'b'*64+'","run_id":"12","run_attempt":"1","provenance":{"attestation_id":"7"}}\n')

class TestVerify(unittest.TestCase):
    def setUp(self):
        self.repo={'full_name':REPO,'private':True,'visibility':'private'}
        self.run_=dict(workflow_id=7,run_attempt=1,head_sha=SHA,head_branch='main',event='push',path='.github/workflows/ci.yaml',head_repository={'full_name':REPO},status='in_progress',run_number=9,
            referenced_workflows=[{'path':TRUSTED+'@'+SIGNER,'sha':SIGNER}])
        self.jobs=[{'name':n,'conclusion':'success','runner_group_id':0,'runner_group_name':'GitHub Actions'} for n in JOBS]
        self.jobs[0]['runner_group_id']=1  # other required jobs may use a self-hosted runner
        self.artifact={'name':'release-metadata-core-12-1','id':3,'expired':False,'size_in_bytes':500}; self.stored=GOOD; self.head=SHA
    def verify(self,r=GOOD,image=IMAGE,required=JOBS,application='core',evidence='github-run',event='push'):
        def api(path):
            return {f'repos/{REPO}':self.repo,f'repos/{REPO}/actions/runs/12':self.run_,f'repos/{REPO}/git/ref/heads/main':{'object':{'sha':self.head}}}[path]
        def pages(path): return [{'jobs':self.jobs}] if '/jobs' in path else [{'artifacts':[self.artifact]}]
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z: z.writestr('release-metadata.json',json.dumps(self.stored))
        with patch('verify.api',side_effect=api),patch('verify.pages',side_effect=pages),patch('verify.gh',return_value=data.getvalue()) as self.gh:
            return verify.verify(r,REPO,image,required,SIGNER,7,event,'12','1',SHA,application,evidence)
    def refused(self,message,**kwargs):
        with self.assertRaisesRegex((RuntimeError,ValueError),message): self.verify(**kwargs)
    def test_accepted_without_attestation(self):
        self.assertEqual(self.verify(),[9,1]); self.gh.assert_called_once(); self.assertNotIn('attestation',self.gh.call_args.args)
    def test_later_promotion(self):
        self.run_|={'status':'completed','conclusion':'success'}; self.assertEqual(self.verify(event='workflow_dispatch'),[9,1])
    def test_repository_that_is_not_private(self):
        for change in ({'private':False,'visibility':'public'},{'private':False},{'visibility':'public'},{'visibility':'internal'},{'private':'true'},{'full_name':'Example-Org/other'}):
            with self.subTest(change=change):
                self.setUp(); self.repo|=change; self.refused('only for private')
    def test_run_outside_the_trusted_workflow(self):
        for used in ([],[{'path':TRUSTED+'@'+SIGNER,'sha':'d'*40}],[{'path':TRUSTED.replace('-private','')+'@'+SIGNER,'sha':SIGNER}],[{'path':'evil/platform-workflows/.github/workflows/container-release-private.yaml@'+SIGNER,'sha':SIGNER}]):
            with self.subTest(used=used): self.run_['referenced_workflows']=used; self.refused('trusted release workflow')
    def test_wrong_run(self):
        for change in ({'workflow_id':8},{'head_branch':'dev'},{'event':'pull_request'},{'path':'.github/workflows/other.yaml'},{'head_sha':'d'*40},{'run_attempt':2},{'head_repository':{'full_name':'fork/trading'}}):
            with self.subTest(change=change): self.setUp(); self.run_|=change; self.refused('run identity mismatch')
    def test_required_jobs(self):
        for i in range(3):
            self.setUp(); self.jobs[i]['conclusion']='failure'; self.refused('required job')
        self.setUp(); self.jobs.append(dict(self.jobs[2])); self.refused('required job')
    def test_release_jobs_need_hosted_runners(self):
        for i in (1,2):
            for change in ({'runner_group_id':1},{'runner_group_name':'Default'}):
                self.setUp(); self.jobs[i]|=change; self.refused('hosted runner')
    def test_policy_must_name_the_jobs_of_the_application(self):
        scout=[j.replace('core','scout') for j in JOBS]
        for required in (scout,JOBS[:1]+JOBS[2:],JOBS+['Again / core / Release metadata'],[JOBS[0],JOBS[1],'Release metadata']):
            with self.subTest(required=required): self.refused('policy',required=required)
    def test_swapped_application(self):
        self.refused('application',application='scout')
        self.refused('image',image=OTHER)
        self.artifact['name']='release-metadata-scout-12-1'; self.refused('artifact missing')
        self.artifact['name']='release-metadata-12-1'; self.refused('artifact missing')
    def test_changed_digest(self):
        self.stored=GOOD|{'image':IMAGE+'@sha256:'+'e'*64}; self.refused('artifact/request mismatch')
    def test_superseded(self): self.head='d'*40; self.refused('superseded')
    def test_evidence_mismatch(self):
        self.refused('metadata schema',evidence='attestation'); self.refused('metadata schema',r=ATTESTED)

class TestSettings(unittest.TestCase):
    VARS={'IMAGE_REPOSITORY':'docker.io/o/app','REQUIRED_JOBS':'["a"]'}
    RUN={'RELEASE_EVIDENCE':'github-run','APPLICATION':'core','INPUT_IMAGE_REPOSITORY':IMAGE,'INPUT_REQUIRED_JOBS':'["b"]'}
    def test_defaults_use_variables(self):
        for extra in ({},{'RELEASE_EVIDENCE':'attestation','APPLICATION':'','INPUT_IMAGE_REPOSITORY':'','INPUT_REQUIRED_JOBS':''}):
            self.assertEqual(verify.settings(self.VARS|extra),('docker.io/o/app',['a'],'','attestation'))
    def test_run_evidence_never_falls_back_to_variables(self):
        self.assertEqual(verify.settings(self.VARS|self.RUN),(IMAGE,['b'],'core','github-run'))
        for key in ('APPLICATION','INPUT_IMAGE_REPOSITORY','INPUT_REQUIRED_JOBS'):
            with self.subTest(key=key), self.assertRaises(RuntimeError): verify.settings(self.VARS|self.RUN|{key:''})
    def test_attestation_takes_no_inputs(self):
        for key in ('APPLICATION','INPUT_IMAGE_REPOSITORY','INPUT_REQUIRED_JOBS'):
            with self.subTest(key=key), self.assertRaises(RuntimeError): verify.settings(self.VARS|{key:self.RUN[key]})

class TestAttestationCommand(unittest.TestCase):
    def test_arguments_are_unchanged(self):
        r=ATTESTED|{'image':'docker.io/o/app@sha256:'+'b'*64}
        answer=json.dumps([{'verificationResult':{'statement':{'predicate':{'runDetails':{'metadata':{'invocationId':f'https://github.com/{REPO}/actions/runs/12/attempts/1'}}}}}}])
        with patch('verify.gh',return_value=answer) as gh: verify.verify_attestation(r,REPO,SIGNER)
        gh.assert_called_once_with('attestation','verify','oci://'+r['image'],'--repo',REPO,'--signer-workflow','Rizz404/platform-workflows/.github/workflows/container-release.yaml','--signer-digest',SIGNER,
            '--source-ref','refs/heads/main','--source-digest',SHA,'--deny-self-hosted-runners','--format','json')
if __name__=='__main__': unittest.main()
