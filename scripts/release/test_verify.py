import io,json,unittest,zipfile
from unittest.mock import patch
from verify import verify

class TestVerify(unittest.TestCase):
    def test_verification(self):
        repo='example-org/sample-api'; image='docker.io/example-org/sample-api'; sha='a'*40
        r=dict(schema_version=1,repository=repo,source_sha=sha,source_ref='refs/heads/main',image=image+'@sha256:'+'b'*64,run_id='12',run_attempt='1',provenance={'attestation_id':'fixture'})
        names=['Backend / Go CI','Container / Release metadata']
        run=dict(workflow_id=7,run_attempt=1,head_sha=sha,head_branch='main',event='push',path='.github/workflows/ci.yaml',head_repository={'full_name':repo},status='in_progress',run_number=9)
        jobs=[{'jobs':[{'name':n,'conclusion':'success'} for n in names]}]
        artifacts=[{'artifacts':[{'name':'release-metadata-12-1','id':3,'expired':False,'size_in_bytes':1000}]}]
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z: z.writestr('release-metadata.json',json.dumps(r))
        invocation=f'https://github.com/{repo}/actions/runs/12/attempts/1'
        def signature(inv): return json.dumps([{'verificationResult':{'statement':{'predicate':{'runDetails':{'metadata':{'invocationId':inv}}}}}}]).encode()
        def check(head, inv, expected):
            with patch('verify.api',side_effect=[run,{'object':{'sha':head}}]),patch('verify.pages',side_effect=[jobs,artifacts]),patch('verify.gh',side_effect=[data.getvalue(),signature(inv)]):
                args=(r,repo,image,names,'c'*40,7,'push','12','1',sha)
                if expected: self.assertEqual(verify(*args),[9,1])
                else:
                    with self.assertRaises(RuntimeError): verify(*args)
        check(sha,invocation,True); check('d'*40,invocation,False); check(sha,invocation+'/wrong',False)
        failed=[{'jobs':[{'name':names[0],'conclusion':'failure'},{'name':names[1],'conclusion':'success'}]}]
        with patch('verify.api',return_value=run),patch('verify.pages',return_value=failed),patch('verify.gh') as gh:
            with self.assertRaises(RuntimeError): verify(r,repo,image,names,'c'*40,7,'push','12','1',sha)
            gh.assert_not_called()
        with patch('verify.api',return_value=run),patch('verify.pages',side_effect=[jobs,[]]),patch('verify.gh') as gh:
            with self.assertRaises(RuntimeError): verify(r,repo,image,names,'c'*40,7,'push','12','1',sha)
            gh.assert_not_called()
        with patch('verify.api') as api:
            with self.assertRaises(RuntimeError): verify(r,repo,image,names,'c'*40,7,'push','12','2',sha)
            api.assert_not_called()
if __name__=='__main__': unittest.main()