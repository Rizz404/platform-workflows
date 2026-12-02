import copy, unittest
from release import validate
REPO='example-org/sample-api'
IMAGE='docker.io/example-org/sample-api'
GOOD=dict(schema_version=1,repository=REPO,source_sha='a'*40,source_ref='refs/heads/main',image=IMAGE+'@sha256:'+'b'*64,run_id='123',run_attempt='1',provenance={'attestation_id':'fixture'})
class TestRelease(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(GOOD,REPO,IMAGE),GOOD)
    def test_invalid(self):
        for key,value in [('schema_version',2),('source_sha',None),('run_id',123),('repository','other/repo'),('source_ref','refs/heads/dev'),('source_sha','abc'),('image',IMAGE+':latest'),('image','docker.io/other/app@sha256:'+'b'*64),('run_id','0'),('run_attempt','-1'),('provenance',{})]:
            with self.subTest(key=key,value=value):
                d=copy.deepcopy(GOOD); d[key]=value
                with self.assertRaises(ValueError): validate(d,REPO,IMAGE)
    def test_other_application(self):
        repo = 'another-org/expense-tracker'
        image = 'docker.io/another-org/expense-tracker'
        data = copy.deepcopy(GOOD)
        data.update(repository=repo, image=image+'@sha256:'+'c'*64)
        self.assertEqual(validate(data,repo,image),data)
        with self.assertRaises(ValueError): validate(data,REPO,IMAGE)
    def test_missing(self):
        d=copy.deepcopy(GOOD); del d['image']
        with self.assertRaises(ValueError): validate(d,REPO,IMAGE)
if __name__=='__main__': unittest.main()
