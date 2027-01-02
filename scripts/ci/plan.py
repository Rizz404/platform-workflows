"""Conservative classifier; only reviewed changes can skip work."""
import json, os, re, subprocess, sys

# Dependency manifests and lockfiles of every supported ecosystem, matched on the file name.
DEPENDENCY_FILES=re.compile(r'(package(-lock)?\.json|bun\.lockb?|pnpm-lock\.yaml|pnpm-workspace\.yaml|yarn\.lock|\.yarnrc\.yml|\.npmrc|go\.(mod|sum|work(\.sum)?)|pom\.xml|(build|settings)\.gradle(\.kts)?|gradle\.(lockfile|properties)|composer\.(json|lock)|pyproject\.toml|(uv|poetry|Pipfile)\.lock|Pipfile|requirements[^/]*\.txt|pubspec\.(yaml|lock)|.*\.(cs|fs|vb)proj|.*\.slnx?|packages\.(config|lock\.json)|Directory\.(Packages|Build)\.props|Directory\.Build\.targets|global\.json|dotnet-tools\.json|nuget\.config)',re.IGNORECASE)
# Always part of the application, whatever the caller's non-app-paths say.
ALWAYS_APP=re.compile(r'\.github/workflows/.*|(.*/)?(Dockerfile[^/]*|[^/]*\.Dockerfile|\.dockerignore|\.gitignore|\.gitattributes|(docker-)?compose[^/]*\.ya?ml)',re.IGNORECASE)
FILE_MODES=('100644','100755')
# A schema change cannot be undone by restoring the previous image, so it always goes through staging.
MIGRATION=re.compile(r'migration|schema|flyway|liquibase|\.sql$',re.IGNORECASE)

def requires_container(changes, patterns, force_full=False):
    if force_full or not changes or not patterns: return True
    rules=[re.compile(p) for p in patterns]
    for status,path in changes:
        if status!='M' or not any(r.fullmatch(path) for r in rules): return True
        if DEPENDENCY_FILES.fullmatch(path.rsplit('/',1)[-1]): return True
        if any(x in path.lower() for x in ('migration','schema','flyway','liquibase','/config/','/db/','/security/','/auth/','docker','compose','lockfile','package.json','pom.xml')): return True
    return False

def affects_app(changes, patterns):
    """changes holds (old mode, new mode, status, path); only plain files on an allowed path are skippable."""
    if not changes or not patterns: return True
    rules=[re.compile(p) for p in patterns]
    for old,new,status,path in changes:
        plain={'M':old==new and new in FILE_MODES,'A':new in FILE_MODES,'D':old in FILE_MODES}.get(status,False)
        if not plain or not any(r.fullmatch(path) for r in rules): return True
        if ALWAYS_APP.fullmatch(path) or DEPENDENCY_FILES.fullmatch(path.rsplit('/',1)[-1]): return True
    return False

def git(cwd,*args):
    return subprocess.check_output(['git',*args],cwd=cwd).decode('utf-8')

def merge_base_side(cwd):
    parents=git(cwd,'rev-list','--parents','-n','1','HEAD').split()
    if len(parents)!=3: raise ValueError('expected PR merge commit')
    return parents[1]

def raw_changes(cwd,old,new):
    fields=git(cwd,'diff-tree','-r','-z','--no-renames','--ignore-submodules=none',old,new).split('\0')
    if fields.pop()!='' or len(fields)%2: raise ValueError('invalid diff')
    changes=[]
    for meta,path in zip(fields[::2],fields[1::2]):
        old_mode,new_mode,_,_,status=meta.lstrip(':').split(' ')
        changes.append((old_mode,new_mode,status,path))
    return changes

def gh_api(path):
    return json.loads(subprocess.check_output(['gh','api',path],timeout=60))

def baseline_jobs(value):
    """One job name, or a JSON array of names that must all succeed in the same run."""
    if not value.startswith('['): return [value]
    names=json.loads(value)
    if not names or not all(isinstance(n,str) for n in names) or len(set(names))!=len(names): raise ValueError('invalid baseline-job')
    return names

def baseline_sha(cwd,env,api):
    """Head of the newest push run on main whose baseline jobs succeeded and that HEAD contains."""
    wanted=set(baseline_jobs(env['BASELINE_JOB']))
    repo=env['GITHUB_REPOSITORY']
    workflow=env['GITHUB_WORKFLOW_REF'].split('@')[0].rsplit('/',1)[1]
    for run in api(f'repos/{repo}/actions/workflows/{workflow}/runs?branch=main&event=push&per_page=100')['workflow_runs']:
        sha=run['head_sha']
        if not re.fullmatch(r'[0-9a-f]{40}',sha): raise ValueError('invalid run SHA')
        if subprocess.run(['git','merge-base','--is-ancestor',sha,'HEAD'],cwd=cwd,capture_output=True).returncode: continue
        # Only the first page: a job beyond it counts as missing, which makes the baseline older, never newer.
        jobs=api(f"repos/{repo}/actions/runs/{run['id']}/jobs?filter=latest&per_page=100")['jobs']
        if wanted<={j['name'] for j in jobs if j['conclusion']=='success'}: return sha
    raise ValueError('no successful baseline run')

def unreleased(cwd,env,api):
    """Every commit since the baseline, newest first, not only the net diff: a failed release must not be skipped."""
    base=baseline_sha(cwd,env,api)
    commits=git(cwd,'rev-list','--first-parent',base+'..HEAD').split()
    if not commits or git(cwd,'rev-parse',commits[-1]+'^1').strip()!=base: raise ValueError('baseline is not on the main history')
    return [raw_changes(cwd,commit+'^1',commit) for commit in commits]

def flash_release(cwd,env,api=gh_api):
    """True only for the first run of a merged pull request that carries the flash label."""
    label=env.get('FLASH_LABEL','')
    if not label or env['FORCE_FULL']!='false': return False
    # A re-run on main always takes the normal path.
    if env['GITHUB_EVENT_NAME']!='push' or env['GITHUB_REF']!='refs/heads/main' or env['GITHUB_RUN_ATTEMPT']!='1': return False
    sha=git(cwd,'rev-parse','HEAD').strip()
    pulls=[p for p in api(f"repos/{env['GITHUB_REPOSITORY']}/commits/{sha}/pulls") if p['merged_at'] and p['merge_commit_sha']==sha and p['base']['ref']=='main']
    if len(pulls)!=1 or label not in [l['name'] for l in pulls[0]['labels']]: return False
    head,*earlier=unreleased(cwd,env,api)
    if any(MIGRATION.search(path) for _,_,_,path in head):
        print('Flash refused: the change touches a migration or schema file'); return False
    # An earlier change that never reached production may have failed the checks a flash release skips.
    if any(affects_app(changes,json.loads(env['NON_APP_PATHS'])) for changes in earlier):
        print('Flash refused: an earlier application change is not released yet'); return False
    return True

def app_changed(cwd,env,api=gh_api):
    if env['FORCE_FULL']!='false': return True
    patterns=json.loads(env['NON_APP_PATHS'])
    if not isinstance(patterns,list) or not all(isinstance(p,str) for p in patterns): raise ValueError('invalid path policy')
    if not patterns: return True
    event=env['GITHUB_EVENT_NAME']
    if event=='pull_request':
        return affects_app(raw_changes(cwd,merge_base_side(cwd),'HEAD'),patterns)
    # A re-run on main is how an operator forces a redeploy.
    if event!='push' or env['GITHUB_REF']!='refs/heads/main' or env['GITHUB_RUN_ATTEMPT']!='1': return True
    return any(affects_app(changes,patterns) for changes in unreleased(cwd,env,api))

def main():
    required=True
    try:
        if os.environ['GITHUB_EVENT_NAME']=='pull_request' and os.environ['FORCE_FULL']=='false':
            cwd=sys.argv[1]
            base=merge_base_side(cwd)
            summary=git(cwd,'diff','--summary','--no-renames',base,'HEAD')
            if summary: raise ValueError('structural or mode changes')
            fields=git(cwd,'diff','--name-status','-z','--no-renames',base,'HEAD').split('\0'); assert fields[-1]==''; fields.pop()
            if len(fields)%2: raise ValueError('invalid diff')
            patterns=json.loads(os.environ['FAST_PATHS'])
            if not isinstance(patterns,list) or not all(isinstance(p,str) for p in patterns): raise ValueError('invalid path policy')
            required=requires_container(list(zip(fields[::2],fields[1::2])),patterns)
    except (KeyError,ValueError,AssertionError,UnicodeError,re.error,subprocess.SubprocessError):
        print('Classification uncertain; require full validation')
    changed=True
    try:
        changed=app_changed(sys.argv[1],os.environ)
    except Exception as error:
        print(f'Could not prove the change is non-app; run everything ({type(error).__name__}: {error})')
    flash=False
    try:
        flash=flash_release(sys.argv[1],os.environ)
    except Exception as error:
        print(f'Could not prove a flash release; use the normal path ({type(error).__name__}: {error})')
    print(f'container-required={str(required).lower()} app-changed={str(changed).lower()} flash={str(flash).lower()}')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('required='+str(required).lower()+'\n')
        f.write('app_changed='+str(changed).lower()+'\n')
        f.write('flash='+str(flash).lower()+'\n')
if __name__=='__main__': main()
