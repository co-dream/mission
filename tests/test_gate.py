"""Exercise the public CLI with disposable local evidence."""
import hashlib, json, os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = (Path(__file__).resolve().parents[1]/'core') / "scripts/mission.py"


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "task"
        self.plan = dict(max_retries=5,agreement="test", approved=True, owner="builder", reply="yes",
                         mode="research", independent=True, scope="fixture", cases={"x": "42"})
        self.pin = None

    def put(self, name, data):
        p = self.base / name
        p.write_text(json.dumps(data), encoding="utf8")
        return p

    def call(self, action, *args, fail=False):
        cmd = [sys.executable, CLI, action, self.root, *args]
        if self.pin:
            cmd.extend(["--pin", self.pin])
        r = subprocess.run(cmd, cwd=self.base, capture_output=True, text=True,env=dict(os.environ,MISSION_HOME=str(self.base)))
        if fail:
            self.assertNotEqual(r.returncode, 0, cmd)
            self.assertIn("BLOCKED:", r.stderr)
        else:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_opening_request_is_not_confirmation(self):
        for bad in ('請用 Mission 派工', '唔確認', '確認，但唔好開始', 'yes, but stop', '確認，照呢個方案開始做，等批准後執行', 'no'):
            self.call('init','--plan',self.put('bad',self.plan | dict(reply=bad)),fail=True)
            self.assertFalse(self.root.exists())

    def test_dispatch_order(self):
        ctx=dict(host='codex',project=str(self.base.resolve()),model='unknown',runtime='fixture',
                 effort='unknown',topics=[],category='code',local=True,public_data=False,dispatch=True,
                 candidates=[dict(host='codex',model='gpt-test',effort='low',available=True,
                                  permitted=True,budget_ok=True,quota_ok=True,tools=['read'])])
        self.plan['learning']=ctx
        frozen=self.put('frozen',42)
        self.plan['limits']=dict(parents=1,builders=1,reviewers=1,source='fixture',unit='offline')
        self.plan['execution']=dict(runner='worker',inputs={'frozen':hashlib.sha256(frozen.read_bytes()).hexdigest()})
        self.pin=self.call('init','--plan',self.put('input',self.plan)).split()[1]
        self.call('lock',fail=True)
        self.assertFalse((self.root/'advice.json').exists())
        self.call('preflight','--runner','host',fail=True)
        self.call('preflight','--runner','worker')
        self.put('frozen',43)
        self.call('lock',fail=True)
        self.put('frozen',42)
        self.call('lock')
        file=self.root/'advice.json'
        ticket=json.loads(file.read_text())['ticket']
        self.call('lock',fail=True)
        self.assertEqual(json.loads(file.read_text())['ticket'],ticket)
        args=['--method','native','--file',self.put('artifact',42)]
        self.call('submit',*args,fail=True)
        self.call('submit',*args,'--ticket','wrong',fail=True)
        self.call('submit',*args,'--ticket',ticket,fail=True)
        receipt=dict(pin=self.pin,ticket=ticket,round=1,parent='host',agent='native',role='builder',evidence='test')
        self.call('child','--file',self.put('event',dict(receipt,status='started')))
        self.call('child','--file',self.put('event',dict(receipt,status='delivered',echo=ticket,
                  sha256=hashlib.sha256((self.base/'artifact').read_bytes()).hexdigest())))
        self.call('submit',*args,'--ticket',ticket)
        file.write_text('{}')
        self.call('check',fail=True)

    def start(self):
        self.pin = self.call("init", "--plan", self.put("input", self.plan)).split()[1]
        self.call("lock")

    def test_lower_limits(self):
        for n in (-1,6,True,"1",None):
            self.call("init","--plan",self.put("bad",self.plan|dict(max_retries=n)),fail=True)
        self.plan["max_retries"]=1
        self.start()
        self.call("pause")
        self.call("resume")
        self.call("retry","--method","a","--reason","x")
        self.call("pause")
        state=self.root/"state.json"
        before=state.read_bytes()
        self.call("resume","--method","b","--reason","x",fail=True)
        self.assertEqual(before,state.read_bytes())
        self.assertEqual(json.loads(self.call("status"))["remaining"],0)

    def test_no_implicit_repair(self):
        del self.plan["max_retries"]
        self.start()
        self.call("retry","--method","a","--reason","x",fail=True)

    def test_consent(self):
        for change in [dict(approved=False), dict(independent=False), dict(reply="")]:
            self.call("init", "--plan", self.put("bad", self.plan | change), fail=True)
        self.start()
        self.call("lock", fail=True)
        self.put("task/plan.json", self.plan | dict(scope="other"))
        self.call("status", fail=True)

    def test_cycle(self):
        self.start()
        self.call("retry", "--reason", "input", "--method", "a")
        self.call("finish", fail=True)
        self.call("pause")
        self.call("submit", "--file", self.put("out", 42), "--method", "a", fail=True)
        self.call("resume")
        version = self.call("submit", "--file", self.base/"out", "--method", "a").split()[1]
        check = {"pin": self.pin, "round": 2, "version": version,
                 "actual": {"x": dict(ok=True, expected="42", observed="42")}}
        for bad in [dict(version="old"), dict(round=1), dict(actual={})]:
            self.call("verify", "--file", self.put("bad", check | bad), fail=True)
        receipt = self.call("verify", "--file", self.put("check", check)).split()[1]
        review = dict(pin=self.pin, round=2, version=version, verification=receipt,
                      verdict="PASS", rechecked={"x":"independently read 42"},
                      independent=True, reviewer="peer", reproduction="read 42", unresolved=[])
        for bad in [dict(reviewer="Builder"), dict(independent=False), dict(unresolved=["bug"]),
                    dict(verdict="FAIL"), dict(rechecked={}), dict(skipped=True)]:
            self.call("review", "--file", self.put("bad", review | bad), fail=True)
        self.call("review", "--file", self.put("review", review))
        self.put("out", 43)
        self.call("finish", fail=True)
        self.put("out", 42)
        self.assertEqual(self.call("finish"), "PASS")
        self.call("audit")
        self.call("check")
        self.call("retry", "--reason", "closed", "--method", "b", fail=True)
        self.plan.update(mode="strategy", previous=dict(dir=str(self.root), pin=self.pin,
                                                       version=version))
        self.pin = None
        self.root = self.base/"second"
        self.start()
        for method in "abcd":
            self.call("retry", "--method", method, "--reason", "test")
        self.call("retry", "--method", "e", "--reason", "test", fail=True)
        self.put("out", 43)
        self.call("check", fail=True)

    def test_inherited_one(self):
        self.plan["max_retries"]=1
        self.start()
        self.call("retry","--reason","x","--method","b")
        version=self.call("submit","--method","b","--file",self.put("art",42)).split()[1]
        meta=dict(pin=self.pin,round=2,version=version)
        v=self.call("verify","--file",self.put("verified",dict(meta,actual=dict(x=dict(
            ok=True,observed="42",expected="42"))))).split()[1]
        self.call("review","--file",self.put("peer",dict(meta,verification=v,reviewer="peer",
            independent=True,reproduction="42",verdict="PASS",unresolved=[],rechecked=dict(x="42"))))
        self.call("finish")
        self.plan.update(previous=dict(dir=str(self.root),version=version,pin=self.pin))
        self.pin=None
        self.root=self.base/"next"
        self.call("init","--plan",self.put("wider",dict(self.plan,max_retries=2)),fail=True)
        self.start()
        before=(self.root/"state.json").read_bytes()
        self.call("retry","--method","next","--reason","x",fail=True)
        self.assertEqual(before,(self.root/"state.json").read_bytes())

    def test_changed_while_paused(self):
        self.start()
        self.call("submit", "--file", self.put("out", 42), "--method", "a")
        self.call("pause")
        self.put("out", 43)
        self.call("resume", fail=True)
        self.call("resume", "--reason", "changed", "--method", "b")
        self.assertEqual(json.loads(self.call("status"))["phase"], "A")
        state = self.root/"state.json"
        self.put(state, json.loads(state.read_text()) | dict(phase="PASS"))
        self.call("check", fail=True)

    def test_budget(self):
        self.start()
        for i, method in enumerate("aabbc"):
            self.call("submit", "--file", self.put(str(i), 42), "--method", method)
            if i == 1:
                self.call("retry", "--reason", "failed", "--method", method, fail=True)
            self.call("retry", "--reason", "failed", "--method", "abbcd"[i])
        self.call("retry", "--reason", "failed", "--method", "x", fail=True)
        self.call("stop")
        self.call("resume", fail=True)


if __name__ == "__main__":
    unittest.main()
