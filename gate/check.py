#!/usr/bin/env python3
"""Read-only scope/integrity gate. Run this exact file from the trusted base commit.
PASS_SCOPE is not milestone acceptance and does not attest semantic correctness.
"""
import argparse, hashlib, json, re, subprocess, sys

def git(*args):
    p = subprocess.run(['git', *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode:
        raise ValueError(f'git {args[0]} failed: {p.stderr.decode(errors="replace").strip()}')
    return p.stdout

def require(ok, message):
    if not ok:
        raise ValueError(message)

def commit(ref):
    return git('rev-parse', '--verify', ref+'^{commit}').decode().strip()

def blob(ref, path):
    return git('show', f'{ref}:{path}')

def tree(ref, path):
    return set(filter(None,git('ls-tree','-r','--name-only','-z',ref,'--',path).decode().split('\0')))

def manifest(ref):
    raw=blob(ref,'SHA256SUMS'); result={}
    for line in raw.decode('utf-8').splitlines():
        match=re.fullmatch(r'([a-f0-9]{64})  (baseline/[^\r\n]+)', line)
        require(match is not None, 'invalid manifest entry')
        digest,path=match.groups()
        require(path not in result and '..' not in path.split('/'), 'invalid or duplicate path')
        result[path]=digest
    require(bool(result),'empty manifest')
    require(tree(ref,'baseline')==set(result),'baseline inventory mismatch')
    for path,digest in result.items():
        require(hashlib.sha256(blob(ref,path)).hexdigest()==digest,f'baseline hash mismatch: {path}')
    return raw

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--base',required=True); ap.add_argument('--candidate'); a=ap.parse_args()
    base=commit(a.base)
    state=json.loads(blob(base,'CONTROL.json'))
    baseline=commit(state['baseline_commit'])
    accepted=commit(state['accepted_commit'])
    git('merge-base','--is-ancestor',baseline,accepted)
    git('merge-base','--is-ancestor',accepted,base)
    require(manifest(baseline)==manifest(base),'manifest differs from initial baseline')
    if not a.candidate:
        print(json.dumps({'result':'PASS_BASELINE','base':base,'milestone':state['current_milestone'],'status':state['status'],'acceptance':False})); return
    candidate=commit(a.candidate)
    require(state['status']=='CANDIDATE_ALLOWED','milestone locked by trusted state')
    require(state.get('external_enforcement')=='OWNER_VERIFIED','external enforcement not confirmed in trusted state')
    git('merge-base','--is-ancestor',base,candidate)
    require(manifest(base)==manifest(candidate),'candidate manifest changed')
    allowed=set(state['allowed_paths']); require(bool(allowed),'empty scope')
    require(all(p.startswith(('design/','src/','config/','tests/','evidence/')) and '..' not in p.split('/') for p in allowed),'invalid scope')
    paths=set(filter(None,git('diff','--name-only','-z','--no-renames',base,candidate).decode().split('\0')))
    require(bool(paths),'empty candidate diff')
    require(paths<=allowed,'out of scope: '+', '.join(sorted(paths-allowed)))
    # Scope is exact, not a directory wildcard. Reject deleted paths and symlinks.
    for path in sorted(paths):
        entry=git('ls-tree','-z',candidate,'--',path).decode().strip('\0')
        require(entry.startswith('100644 blob ') or entry.startswith('100755 blob '),'not a regular file: '+path)
        if state['current_milestone']=='M03':
            require(path=='design/M03_Concept.md' and entry.startswith('100644 blob '),'M03 is document only')
            require(bool(blob(candidate,path).strip()),'empty concept')
    git('diff','--check',base,candidate)
    print(json.dumps({'result':'PASS_SCOPE','base':base,'candidate':candidate,'milestone':state['current_milestone'],'paths':sorted(paths),'acceptance':False,'review_required':state['required_approvals']}))

if __name__=='__main__':
    try: main()
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, UnicodeError) as e:
        print(json.dumps({'result':'FAIL','reason':str(e),'acceptance':False}),file=sys.stderr); sys.exit(1)
