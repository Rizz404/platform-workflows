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

TRUSTED='Rizz404/platform-workflows/.github/workflows/'

def own_jobs(required,application):
    """The metadata job and the build job beside it. Their names hold the application, so it is checked against its own build."""
    suffix=f' / {application} / Release metadata'
    metadata=[x for x in required if x.endswith(suffix)]
    require(len(metadata)==1,'policy needs exactly one metadata job of the application')
    build=metadata[0][:-len('Release metadata')]+'Build / Container Build & Security'
    require(build in required,'build job missing from policy')
    return metadata[0],build

def verify(r,repo,image_repo,required,signer,workflow_id,event,run_id,attempt,sha,application='',evidence='attestation'):
    validate(r,repo,image_repo,application,evidence)
    require(re.fullmatch(r'[0-9a-f]{40}',signer),'invalid signer SHA')
    require(type(workflow_id) is int and workflow_id>0,'invalid registered workflow ID')
    require(isinstance(required,list) and len(required)==len(set(required)) and all(isinstance(x,str) and x for x in required),'invalid required jobs')
    require(any(x.endswith('Release metadata') for x in required),'metadata job missing from policy')
    by_run=evidence=='github-run'
    if by_run:
        hosted=own_jobs(required,application)
        info=api(f'repos/{repo}')
        require(info['full_name'].lower()==repo.lower() and info['private'] is True and info['visibility']=='private','run evidence is only for private repositories')
    rid=r['run_id']; ra=r['run_attempt']
    if event=='push':
        require((rid,ra,r['source_sha'])==(run_id,attempt,sha),'different release run')
    else: require(event=='workflow_dispatch','event not allowed')
    run=api(f'repos/{repo}/actions/runs/{rid}')
    require(run['workflow_id']==workflow_id and str(run['run_attempt'])==ra and run['head_sha']==r['source_sha'] and run['head_branch']=='main' and run['event']=='push' and run['path'].split('@')[0]=='.github/workflows/ci.yaml' and run['head_repository']['full_name'].lower()==repo.lower(),'run identity mismatch')
    require(run['status']=='in_progress' if event=='push' else run['status']=='completed' and run['conclusion'] in ('success','failure'),'release run not eligible')
    if by_run: require(any(w['path'].split('@')[0]==TRUSTED+'container-release-private.yaml' and w['sha']==signer for w in run['referenced_workflows']),'run does not use the trusted release workflow')
    jobs=[j for page in pages(f'repos/{repo}/actions/runs/{rid}/attempts/{ra}/jobs?per_page=100') for j in page['jobs']]
    for name in required:
        found=[j for j in jobs if j['name']==name]
        require(len(found)==1 and found[0]['conclusion']=='success','required job not successful: '+name)
        if by_run and name in hosted: require(found[0]['runner_group_id']==0 and found[0]['runner_group_name']=='GitHub Actions','build did not run on a GitHub-hosted runner')
    name=f'release-metadata-{application}-{rid}-{ra}' if application else f'release-metadata-{rid}-{ra}'
    arts=[a for page in pages(f'repos/{repo}/actions/runs/{rid}/artifacts?per_page=100') for a in page['artifacts'] if a['name']==name and not a['expired']]
    require(len(arts)==1 and arts[0]['size_in_bytes']<65536,'release artifact missing/ambiguous')
    with zipfile.ZipFile(io.BytesIO(gh('api',f"repos/{repo}/actions/artifacts/{arts[0]['id']}/zip"))) as z:
        require(z.namelist()==['release-metadata.json'] and z.getinfo('release-metadata.json').file_size<8192,'invalid archive')
        require(json.loads(z.read('release-metadata.json'))==r,'artifact/request mismatch')
    if not by_run: verify_attestation(r,repo,signer)
    require(api(f'repos/{repo}/git/ref/heads/main')['object']['sha']==r['source_sha'],'superseded release')
    n=run['run_number']; require(type(n) is int and n>0,'invalid run number')
    return [n,int(ra)]

def verify_attestation(r,repo,signer):
    verified=json.loads(gh('attestation','verify','oci://'+r['image'],'--repo',repo,'--signer-workflow',TRUSTED+'container-release.yaml','--signer-digest',signer,'--source-ref','refs/heads/main','--source-digest',r['source_sha'],'--deny-self-hosted-runners','--format','json'))
    expected=f"https://github.com/{repo}/actions/runs/{r['run_id']}/attempts/{r['run_attempt']}".lower()
    require(any(v['verificationResult']['statement']['predicate']['runDetails']['metadata']['invocationId'].rstrip('/').lower()==expected for v in verified),'provenance invocation mismatch')

def settings(e):
    """Run evidence takes everything from the caller's inputs, so a repository variable of another application never fills a gap."""
    evidence=e.get('RELEASE_EVIDENCE','attestation'); application=e.get('APPLICATION','')
    image=e.get('INPUT_IMAGE_REPOSITORY',''); jobs=e.get('INPUT_REQUIRED_JOBS','')
    if evidence=='github-run': require(application and image and jobs,'run evidence needs application, image-repository and required-jobs inputs')
    else:
        require(not (application or image or jobs),'attested releases take the application from repository variables')
        image,jobs=e['IMAGE_REPOSITORY'],e['REQUIRED_JOBS']
    return image,json.loads(jobs),application,evidence

def main():
    e=os.environ; r=json.loads(e['METADATA']); image,jobs,application,evidence=settings(e)
    o=verify(r,e['GITHUB_REPOSITORY'],image,jobs,e['SIGNER_SHA'],int(e['RELEASE_WORKFLOW_ID']),e['GITHUB_EVENT_NAME'],e['GITHUB_RUN_ID'],e['GITHUB_RUN_ATTEMPT'],e['GITHUB_SHA'],application,evidence)
    with open(e['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('release_order='+json.dumps(o,separators=(',',':'))+'\n')
if __name__=='__main__': main()
