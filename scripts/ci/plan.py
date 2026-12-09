"""Conservative classifier; only reviewed modifications can use the fast path."""
import json, os, re, subprocess, sys

# Dependency manifests and lockfiles of every supported ecosystem, matched on the file name.
DEPENDENCY_FILES=re.compile(r'(package(-lock)?\.json|bun\.lockb?|pnpm-lock\.yaml|pnpm-workspace\.yaml|yarn\.lock|\.yarnrc\.yml|\.npmrc|go\.(mod|sum|work(\.sum)?)|pom\.xml|(build|settings)\.gradle(\.kts)?|gradle\.(lockfile|properties)|composer\.(json|lock)|pyproject\.toml|(uv|poetry|Pipfile)\.lock|Pipfile|requirements[^/]*\.txt|pubspec\.(yaml|lock)|.*\.(cs|fs|vb)proj|packages\.lock\.json|Directory\.(Packages|Build)\.props|global\.json)',re.IGNORECASE)

def requires_container(changes, patterns, force_full=False):
    if force_full or not changes or not patterns: return True
    rules=[re.compile(p) for p in patterns]
    for status,path in changes:
        if status!='M' or not any(r.fullmatch(path) for r in rules): return True
        if DEPENDENCY_FILES.fullmatch(path.rsplit('/',1)[-1]): return True
        if any(x in path.lower() for x in ('migration','schema','flyway','liquibase','/config/','/db/','/security/','/auth/','docker','compose','lockfile','package.json','pom.xml')): return True
    return False

def main():
    required=True
    try:
        if os.environ['GITHUB_EVENT_NAME']=='pull_request' and os.environ['FORCE_FULL']=='false':
            cwd=sys.argv[1]
            parents=subprocess.check_output(['git','rev-list','--parents','-n','1','HEAD'],cwd=cwd,text=True).split()
            if len(parents)!=3: raise ValueError('expected PR merge commit')
            summary=subprocess.check_output(['git','diff','--summary','--no-renames',parents[1],parents[0]],cwd=cwd)
            if summary: raise ValueError('structural or mode changes')
            raw=subprocess.check_output(['git','diff','--name-status','-z','--no-renames',parents[1],parents[0]],cwd=cwd)
            fields=raw.decode('utf-8').split('\0'); assert fields[-1]==''; fields.pop()
            if len(fields)%2: raise ValueError('invalid diff')
            patterns=json.loads(os.environ['FAST_PATHS'])
            if not isinstance(patterns,list) or not all(isinstance(p,str) for p in patterns): raise ValueError('invalid path policy')
            required=requires_container(list(zip(fields[::2],fields[1::2])),patterns)
    except (KeyError,ValueError,AssertionError,UnicodeError,re.error,subprocess.SubprocessError):
        print('Classification uncertain; require full validation')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('required='+str(required).lower()+'\n')
if __name__=='__main__': main()