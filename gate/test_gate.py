"""Synthetic fixtures only. No project data, credentials or network."""
import hashlib, json, os, pathlib, subprocess, sys, tempfile, unittest

CHECK = pathlib.Path(__file__).with_name('check.py').resolve()

class ScopeGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Synthetic Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.write('baseline/example.txt', 'synthetic baseline\n')
        self.write('SHA256SUMS', hashlib.sha256(b'synthetic baseline\n').hexdigest()+'  baseline/example.txt\n')
        self.write('gate/check.py', CHECK.read_text())
        self.commit()
        self.baseline = self.git('rev-parse', 'HEAD')
        self.state = {'baseline_commit':self.baseline,'accepted_commit':self.baseline,'current_milestone':'M03','status':'LOCKED_PENDING_EXTERNAL_ENFORCEMENT','external_enforcement':'NOT_VERIFIED','allowed_paths':['design/M03_Concept.md'],'required_approvals':['independent review']}
        self.control()
        self.locked = self.git('rev-parse', 'HEAD')
    def git(self,*args):
        return subprocess.check_output(['git',*args],cwd=self.root,stderr=subprocess.STDOUT,text=True).strip()
    def write(self,path,value):
        p=self.root/path; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(value)
    def commit(self):
        self.git('add','-A'); self.git('commit','-qm','synthetic change')
    def control(self):
        self.write('CONTROL.json',json.dumps(self.state)+'\n'); self.commit()
    def unlock(self):
        self.state.update(status='CANDIDATE_ALLOWED',external_enforcement='OWNER_VERIFIED'); self.control(); return self.git('rev-parse','HEAD')
    def candidate(self,path='design/M03_Concept.md',content='Synthetic concept\n'):
        self.write(path,content); self.commit(); return self.git('rev-parse','HEAD')
    def check(self,base,candidate=None,expected='FAIL'):
        args=[sys.executable,str(CHECK),'--base',base]
        if candidate: args+=['--candidate',candidate]
        p=subprocess.run(args,cwd=self.root,capture_output=True,text=True)
        out=json.loads(p.stdout if p.returncode==0 else p.stderr)
        self.assertEqual(expected,out['result'],out); self.assertFalse(out['acceptance']); self.assertEqual(expected=='FAIL',p.returncode!=0)
    def test_baseline(self): self.check(self.locked,expected='PASS_BASELINE')
    def test_locked(self): self.check(self.locked,self.candidate())
    def test_allowed(self): self.check(self.unlock(),self.candidate(),expected='PASS_SCOPE')
    def test_missing_external_verification(self):
        self.state['status']='CANDIDATE_ALLOWED'; self.control(); self.check(self.git('rev-parse','HEAD'),self.candidate())
    def test_outside_scope(self): self.check(self.unlock(),self.candidate('src/unapproved.py','pass\n'))
    def test_baseline_change(self): self.check(self.unlock(),self.candidate('baseline/example.txt','tampered\n'))
    def test_manifest_change(self): self.check(self.unlock(),self.candidate('SHA256SUMS','invalid\n'))
    def test_control_change(self): self.check(self.unlock(),self.candidate('CONTROL.json','{}\n'))
    def test_validator_change(self): self.check(self.unlock(),self.candidate('gate/check.py','pass\n'))
    def test_workflow_change(self): self.check(self.unlock(),self.candidate('.github/workflows/test.yml','name: replaced\n'))
    def test_empty_concept(self): self.check(self.unlock(),self.candidate(content='\n'))
    def test_symlink(self):
        base=self.unlock(); p=self.root/'design/M03_Concept.md';p.parent.mkdir();p.symlink_to('../CONTROL.json');self.commit();self.check(base,self.git('rev-parse','HEAD'))
    def test_unrelated_candidate(self):
        base=self.unlock();self.git('checkout','-q','--detach',self.locked);self.check(base,self.candidate())

if __name__=='__main__': unittest.main(verbosity=2)
