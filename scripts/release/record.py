import json, os, re, subprocess, tempfile, time
from pathlib import Path
from release import validate

def run(*args,cwd=None):
    return subprocess.check_output(args,cwd=cwd,text=True).strip()
def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def wait_for_record_merge(git, gh, url, branch, timeout=600):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        pr = json.loads(
            gh(
                'pr', 'view', url,
                '--json', 'mergeStateStatus,state,headRefOid'
            )
        )

        if pr['state'] == 'MERGED':
            return

        require(pr['state'] == 'OPEN', 'record PR no longer open')

        merge_state = pr['mergeStateStatus']

        if merge_state in ('BEHIND', 'CLEAN'):
            local_head = git('rev-parse', 'HEAD')

            require(
                local_head == pr['headRefOid'],
                'record PR head changed unexpectedly'
            )

        if merge_state == 'BEHIND':
            print('Record PR behind main; rebasing', flush=True)

            git('fetch', 'origin', 'main')
            git('rebase', 'origin/main')
            git(
                'push',
                f'--force-with-lease=refs/heads/{branch}:{local_head}',
                'origin',
                f'HEAD:refs/heads/{branch}'
            )

        elif merge_state == 'CLEAN':
            try:
                gh(
                    'pr', 'merge', url,
                    '--squash',
                    '--match-head-commit', local_head
                )
            except subprocess.CalledProcessError:
                print(
                    'Record merge rejected; checking PR state again',
                    flush=True
                )
            else:
                result = json.loads(
                    gh('pr', 'view', url, '--json', 'state')
                )

                if result['state'] == 'MERGED':
                    return

        time.sleep(10)

    raise RuntimeError('record PR checks/merge timeout')

def main():
    evidence=json.loads(os.environ['EVIDENCE']); repo=os.environ['SOURCE_REPO']
    app=os.environ['CD_APPLICATION']; target=evidence['environment']
    image_repo=os.environ['CD_IMAGE_REPOSITORY']
    owner=os.environ['CD_INFRA_OWNER']; infra_name=os.environ['CD_INFRA_REPOSITORY']
    bot=os.environ['CD_BOT_LOGIN']
    require(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',app),'invalid application slug')
    require(all(re.fullmatch(r'[A-Za-z0-9_.-]+',v) and v not in ('.','..') for v in (owner,infra_name)),'invalid infrastructure repository')
    require(re.fullmatch(r'[A-Za-z0-9-]+\[bot\]',bot),'invalid bot identity')
    require(target in ('staging','production') and evidence['application']==app and evidence['status']=='verified' and evidence['schema_version']==1,'bad evidence')
    r=validate(evidence['release'],repo,image_repo,app,os.environ.get('RELEASE_EVIDENCE','attestation'))
    seq=evidence['sequence']; require(type(seq) is int and seq>0,'invalid sequence')
    infra=owner+'/'+infra_name; branch=f'bot/deploy-{app}-{target}'
    path=f'deployments/{app}/{target}.yaml'
    with tempfile.TemporaryDirectory() as tmp:
        run('gh','auth','setup-git')
        run('gh','repo','clone',infra,tmp,'--','--branch','main','--single-branch')
        def git(*args): return run('git',*args,cwd=tmp)
        def gh(*args): return run('gh',*args,'--repo',infra,cwd=tmp)
        prs=json.loads(gh('pr','list','--head',branch,'--state','open','--json','number'))
        require(len(prs)<=1,'ambiguous record PR')
        # Close stale unmerged proposals before creating a new one. Never leave old auto-merge armed.
        for pr in prs:
            gh('pr','close',str(pr['number']))
        git('fetch','origin','main'); git('switch','-C',branch,'origin/main')
        f=Path(tmp)/path; s=f.read_text()
        fields={'deployment_image':json.dumps(r['image']),'deployment_revision':json.dumps(r['source_sha']),'deployment_sequence':str(seq)}
        m=re.findall(r'^deployment_sequence:\s*([0-9]+)\s*$',s,re.M)
        require(len(m)==1 and seq>=int(m[0]),'stale record or missing sequence')
        for k,v in fields.items():
            s,n=re.subn(r'^'+k+r':[ \t]*[^\n]*$',lambda _: k+': '+v,s,flags=re.M)
            require(n==1,'missing or duplicate manifest field: '+k)
        if seq==int(m[0]): require(s==f.read_text(),'sequence reused with different data')
        f.write_text(s)
        if not git('status','--porcelain'): return
        git('config','user.name',bot); git('config','user.email',bot+'@users.noreply.github.com')
        git('add','--',path); git('commit','-m','chore(deploy): record '+app+' '+target)
        old=git('ls-remote','origin','refs/heads/'+branch).split()
        expected=old[0] if old else ''
        git('push',f'--force-with-lease=refs/heads/{branch}:{expected}','origin',f'HEAD:refs/heads/{branch}')
        url=gh('pr','create','--head',branch,'--base','main','--title',f'chore(deploy): record {app} {target}','--body',f'Verified runtime release {r["source_sha"]}; sequence {seq}.')
        # Wait for checks; only request merge after they pass. No persistent auto-merge.
        try:
            deadline=time.monotonic()+600
            while time.monotonic()<deadline:
                pr=json.loads(gh('pr','view',url,'--json','mergeStateStatus,state,headRefOid'))
                if pr['state']=='MERGED': return
                if pr['mergeStateStatus']=='BEHIND':
                    # Safe rebase of one known record change on latest main; rerun checks.
                    git('fetch','origin','main'); before=git('rev-parse','HEAD'); git('rebase','origin/main'); git('push',f'--force-with-lease=refs/heads/{branch}:{before}','origin',f'HEAD:refs/heads/{branch}')
                elif pr['mergeStateStatus']=='CLEAN':
                    gh('pr','merge',url,'--squash','--match-head-commit',pr['headRefOid'])
                    if json.loads(gh('pr','view',url,'--json','state'))['state']=='MERGED': return
                time.sleep(10)
            raise RuntimeError('record PR checks/merge timeout')
        except Exception:
            # Close unmerged PR; retry sync from fresh server status, never redeploy to fix Git.
            try:
                wait_for_record_merge(git, gh, url, branch)
            except Exception:
                # Close unmerged PR; retry from fresh runtime evidence.
                try:
                    gh('pr', 'close', url)
                except Exception:
                    pass
                raise
if __name__=='__main__': main()
