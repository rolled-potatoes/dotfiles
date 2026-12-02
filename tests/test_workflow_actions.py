import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


INBOX = Path(__file__).resolve().parents[1] / 'workflow-inbox'


class WorkflowActionsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.env = dict(os.environ, HOME=temp.name)
        root = Path(temp.name) / 'codex-workflow-inbox/result'
        root.mkdir(parents=True)
        self.folder = root / 'TASK'
        self.version = 0

    def step(self, state, *args, ok=True, version=None):
        cmd = [sys.executable, INBOX / 'bin/workflow', 'TASK',
               str(self.version if version is None else version), state, '검증 근거', *args]
        result = subprocess.run(cmd, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        self.version += int(ok)
        data = json.loads((self.folder / 'status.json').read_text())
        self.assertEqual(data['version'], self.version)
        return data

    def row(self):
        request = dict(id=1, method='tools/call', params=dict(name='list_inbox'))
        output = subprocess.check_output(
            [sys.executable, INBOX / 'plugins/workflow-inbox/server.py'],
            input=json.dumps(request), text=True, env=self.env)
        return json.loads(output)['result']['structuredContent']['tasks'][0]

    def develop(self):
        for state in ['계획중', '개발대기', '개발중', '개발완료']:
            self.step(state)

    def test_local_merge(self):
        self.develop()
        self.step('작업완료', '--action', '병합됨', ok=False)
        self.step('작업완료', '--action', '병합됨', '--target', 'feature/parent')
        self.step('아카이브')
        self.step('복원')
        row = self.row()
        self.assertEqual((row['state'], row['action']), ('작업완료', '병합됨'))
        self.assertIn('feature/parent', row['result'])
        self.step('작업완료', '--action', '폐기됨', ok=False)

    def test_optional_pr_ci_and_rework(self):
        self.develop()
        for action in ['PR 생성 중', 'CI 대기', 'CI 실행 중']:
            self.step('개발완료', '--action', action)
        self.step('개발중', '--action', 'CI 실패 수정 중')
        self.step('개발중', '--action', '테스트 중')
        self.step('개발완료', '--action', '병합 대기')
        self.step('작업완료', '--action', '병합됨', '--target', 'main')

    def test_wait_and_discard(self):
        self.step('계획중', '--action', '사용자 입력 대기')
        (self.folder / 'decision.md').write_text('어떤 결정을 기다리나요?')
        self.assertTrue(self.row()['question'])
        self.step('계획중', '--action', '외부 결정 대기', ok=False, version=0)
        self.step('계획중', '--action', 'CI 실행 중', ok=False)
        self.step('계획중', '--action', '외부 결정 대기')
        self.step('아카이브')
        self.step('복원')
        self.assertEqual(self.row()['action'], '외부 결정 대기')
        self.step('계획중', '--action', '')
        self.assertFalse(self.row()['question'])
        self.step('작업완료', '--action', '폐기됨')
        self.assertEqual(self.row()['result'], '검증 근거')

    def test_legacy_question_and_completion(self):
        for state in ['계획중', '개발대기', '계획수정']:
            self.step(state)
        self.assertEqual(self.row()['next'], '제품 결정 필요')
        self.step('계획수정', '--action', '계획 보완 중')
        self.assertFalse(self.row()['question'])
        path = self.folder / 'status.json'
        path.write_text(json.dumps(dict(id='TASK', version=3, state='개발완료', history=[])))
        self.assertEqual(self.row()['state'], '개발완료')
        self.assertEqual(self.row()['action'], '')
