"""Verify release on trusted hosted runner; never execute caller source."""
import io, json, os, re, subprocess, zipfile
from pathlib import Path
from release import validate

def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def gh(*args):
    return subprocess.check_output(['gh',*args],timeout=180)
def api(path): return json.loads(gh('api',path))
def pages(path): return json.loads(gh('api','--paginate','--slurp',path))

def verify(r,repo,image_repo,required,signer,workflow_id,event,run_id,attempt,sha):
    validate(r,repo,image_repo)
    require(re.fullmatch(r'[0-9a-f]{40}',signer),'invalid signer SHA')
    require(type(workflow_id) is int and workflow_id>0,'invalid registered workflow ID')
    require(isinstance(required,list) and len(required)==len(set(required)) and all(isinstance(x,str) and x for x in required),'invalid required jobs')
    require(any(x.endswith('Release metadata') for x in required),'metadata job missing from policy')
    rid=r['run_id']; ra=r['run_attempt']
    if event=='push':
        require((rid,ra,r['source_sha'])==(run_id,attempt,sha),'different release run')
    else: require(event=='workflow_dispatch','event not allowed')
    run=api(f'repos/{repo}/actions/runs/{rid}')
    require(run['workflow_id']==workflow_id and str(run['run_attempt'])==ra and run['head_sha']==r['source_sha'] and run['head_branch']=='main' and run['event']=='push' and run['path'].split('@')[0]=='.github/workflows/ci.yaml' and run['head_repository']['full_name'].lower()==repo.lower(),'run identity mismatch')
    require(run['status']=='in_progress' if event=='push' else run['status']=='completed' and run['conclusion'] in ('success','failure'),'release run not eligible')
    jobs=[j for page in pages(f'repos/{repo}/actions/runs/{rid}/attempts/{ra}/jobs?per_page=100') for j in page['jobs']]
    for name in required:
        found=[j for j in jobs if j['name']==name]
        require(len(found)==1 and found[0]['conclusion']=='success','required job not successful: '+name)
    name=f'release-metadata-{rid}-{ra}'
    arts=[a for page in pages(f'repos/{repo}/actions/runs/{rid}/artifacts?per_page=100') for a in page['artifacts'] if a['name']==name and not a['expired']]
    require(len(arts)==1 and arts[0]['size_in_bytes']<65536,'release artifact missing/ambiguous')
    with zipfile.ZipFile(io.BytesIO(gh('api',f"repos/{repo}/actions/artifacts/{arts[0]['id']}/zip"))) as z:
        require(z.namelist()==['release-metadata.json'] and z.getinfo('release-metadata.json').file_size<8192,'invalid archive')
        require(json.loads(z.read('release-metadata.json'))==r,'artifact/request mismatch')
    verified=json.loads(gh('attestation','verify','oci://'+r['image'],'--repo',repo,'--signer-workflow','Rizz404/platform-workflows/.github/workflows/container-release.yaml','--signer-digest',signer,'--source-ref','refs/heads/main','--source-digest',r['source_sha'],'--deny-self-hosted-runners','--format','json'))
    expected=f'https://github.com/{repo}/actions/runs/{rid}/attempts/{ra}'.lower()
    require(any(v['verificationResult']['statement']['predicate']['runDetails']['metadata']['invocationId'].rstrip('/').lower()==expected for v in verified),'provenance invocation mismatch')
    require(api(f'repos/{repo}/git/ref/heads/main')['object']['sha']==r['source_sha'],'superseded release')
    n=run['run_number']; require(type(n) is int and n>0,'invalid run number')
    return [n,int(ra)]

def main():
    e=os.environ; r=json.loads(e['METADATA'])
    o=verify(r,e['GITHUB_REPOSITORY'],e['IMAGE_REPOSITORY'],json.loads(e['REQUIRED_JOBS']),e['SIGNER_SHA'],int(e['RELEASE_WORKFLOW_ID']),e['GITHUB_EVENT_NAME'],e['GITHUB_RUN_ID'],e['GITHUB_RUN_ATTEMPT'],e['GITHUB_SHA'])
    with open(e['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('release_order='+json.dumps(o,separators=(',',':'))+'\n')
if __name__=='__main__': main()