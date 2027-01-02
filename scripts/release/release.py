import json, os, re
from pathlib import Path

SLUG = r'[a-z0-9]+(?:-[a-z0-9]+)*'

def validate(d, repo, image_repo, application='', evidence='attestation'):
    """Version 1 names an attestation, version 2 has only GitHub run evidence. The caller says which one it expects,
    so neither can stand in for the other."""
    if evidence not in ('attestation', 'github-run'):
        raise ValueError('unknown release evidence')
    keys = {'schema_version','repository','source_sha','source_ref','image','run_id','run_attempt','provenance'}
    by_run = evidence == 'github-run'
    if by_run: keys.add('application')
    if not isinstance(d, dict) or set(d) != keys or type(d['schema_version']) is not int or d['schema_version'] != (2 if by_run else 1):
        raise ValueError('unsupported metadata schema')
    if any(not isinstance(d[k], str) for k in ('repository','source_sha','source_ref','image','run_id','run_attempt')):
        raise ValueError('invalid metadata field type')
    if d['repository'] != repo or d['source_ref'] != 'refs/heads/main':
        raise ValueError('wrong repository/ref')
    if not re.fullmatch(r'[0-9a-f]{40}', d['source_sha']):
        raise ValueError('invalid source SHA')
    if not re.fullmatch(re.escape(image_repo)+r'@sha256:[0-9a-f]{64}', d['image']):
        raise ValueError('invalid image reference')
    for k in ('run_id','run_attempt'):
        if not re.fullmatch(r'[1-9][0-9]*', d[k]):
            raise ValueError('invalid '+k)
    if by_run:
        if d['provenance'] != {'type': 'github-run'}:
            raise ValueError('invalid run evidence')
        if not isinstance(d['application'], str) or not re.fullmatch(SLUG, d['application']) or d['application'] != application:
            raise ValueError('wrong application')
        if not re.fullmatch(re.escape('ghcr.io/'+repo.split('/')[0].lower()+'/')+r'[a-z0-9]+(?:[._/-]+[a-z0-9]+)*', image_repo):
            raise ValueError('run evidence requires a ghcr.io image of the repository owner')
        return d
    if not isinstance(d['provenance'],dict) or set(d['provenance']) != {'attestation_id'} or not isinstance(d['provenance']['attestation_id'],str) or not d['provenance']['attestation_id'].strip():
        raise ValueError('missing attestation ID')
    return d

def generate():
    if os.environ['GITHUB_EVENT_NAME'] != 'push':
        raise ValueError('not a push')
    evidence = os.environ.get('RELEASE_EVIDENCE', 'attestation')
    if evidence == 'github-run' and os.environ.get('REPOSITORY_PRIVATE') != 'true':
        raise ValueError('run evidence is only for private repositories')
    data = dict(schema_version=1,repository=os.environ['GITHUB_REPOSITORY'],source_sha=os.environ['GITHUB_SHA'],source_ref=os.environ['GITHUB_REF'],image=os.environ['IMAGE_REF'],run_id=os.environ['GITHUB_RUN_ID'],run_attempt=os.environ['GITHUB_RUN_ATTEMPT'],provenance={'type':'github-run'} if evidence == 'github-run' else {'attestation_id':os.environ['ATTESTATION_ID']})
    application = os.environ.get('APPLICATION', '')
    if evidence == 'github-run': data.update(schema_version=2, application=application)
    validate(data,os.environ['GITHUB_REPOSITORY'],os.environ['IMAGE_REPO'],application,evidence)
    raw=json.dumps(data,separators=(',',':'))
    Path('release-metadata.json').write_text(raw+'\n',encoding='utf-8')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('metadata='+raw+'\n')

if __name__=='__main__':
    generate()
