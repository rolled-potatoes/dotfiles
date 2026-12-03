import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "goals.py"


class GoalFlow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.env = {**os.environ, "PATH": folder.name + ":" + os.environ["PATH"],
                    "WORK_GOALS_HOME": folder.name, "WORK_GOALS_AGENT": "test-main"}
        self.stub("paseo", 'echo "$*" >> "$WORK_GOALS_HOME/sends"')
        self.spec = self.root / "spec.md"
        self.spec.write_text("전체 범위와 검증 기준")

    def stub(self, name, script):
        file = self.root / name
        file.write_text("#!/bin/sh\n" + script + "\n")
        file.chmod(0o700)

    def run_cli(self, action, *args, ok=True):
        command = [sys.executable, str(CLI), action, "example", *map(str,args)]
        result = subprocess.run(command, env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        return result.stderr

    def create(self, kind="code"):
        self.run_cli("create", "목표", "--kind", kind)

    def ready(self, kind="code"):
        self.create(kind)
        self.run_cli("approve", self.spec, "integration")

    def test_whole_spec_decision_and_revisions(self):
        self.create()
        self.run_cli("complete", ok=False)
        self.run_cli("plan", "p", "정책")
        self.run_cli("approve", self.spec, "integration", ok=False)
        self.run_cli("report", "p", "정책 제안")
        self.run_cli("ask", "q", "정책 선택?", "범위")
        self.run_cli("approve", self.spec, "integration", ok=False)
        event = self.run_cli("decide", "q", "안 A", "이유")["events"][-1]["fields"]
        self.assertEqual([event["question"], event["decision"], event["reason"]], ["정책 선택?", "안 A", "이유"])
        self.run_cli("approve", self.spec, "integration")
        self.run_cli("replan", "범위 변경")
        self.spec.write_text("두 번째 명세")
        versions = self.run_cli("approve", self.spec, "integration")["revisions"]
        self.assertEqual([v["spec"] for v in versions], ["전체 범위와 검증 기준", "두 번째 명세"])
        self.run_cli("dispatch", 1, ok=False)

    def test_concurrent_dispatch(self):
        self.ready()
        command = [sys.executable, str(CLI), "dispatch", "example", "1"]
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: subprocess.run(command, env=self.env, capture_output=True).returncode, range(2)))
        self.assertEqual(sorted(results), [0, 1])
        self.assertEqual(len((self.root/"sends").read_text().splitlines()), 1)
        self.run_cli("begin", 1)
        self.run_cli("begin", 1, ok=False)

    def test_dispatch_failure_recovery_and_artifact(self):
        self.ready("artifact")
        self.stub("paseo", "exit 1")
        self.run_cli("dispatch", 1, ok=False)
        self.assertEqual(self.run_cli("show")["phase"], "queued")
        self.run_cli("begin", 1)
        self.run_cli("task", "a", "문서 작성", "검토")
        self.run_cli("claim", "a", "작성자")
        self.run_cli("task", "b", "요약", "검토", "--after", "a")
        self.run_cli("claim", "b", "편집자", ok=False)
        self.run_cli("report", "a", "원본")
        self.run_cli("claim", "b", "편집자")
        self.run_cli("report", "b", "요약")
        self.assertEqual(self.run_cli("deliver", "최종 문서", "검토 완료")["phase"], "review")
        self.run_cli("merged", ok=False)
        done = self.run_cli("complete")
        self.assertEqual(done["phase"], "done")
        self.assertEqual(done["result"], "최종 문서")
        self.assertEqual(done["events"][-1]["action"], "complete")
        self.assertEqual(self.run_cli("complete"), done)

    def test_completion_of_reviewed_code(self):
        self.check_pr_completion("complete")

    def test_existing_merge_command(self):
        self.check_pr_completion("merged")

    def check_pr_completion(self, command):
        self.ready()
        self.run_cli("dispatch", 1)
        self.run_cli("begin", 1)
        self.run_cli("task", "a", "구현", "통합 검증")
        self.run_cli("claim", "a", "worker")
        self.run_cli("report", "a", "결과 SHA")
        self.stub("gh", """echo '{"state":"OPEN","headRefName":"integration"}'""")
        self.assertEqual(self.run_cli("review", "https://github.com/example/repo/pull/1", "검증 통과")["phase"], "review")
        self.run_cli("merged", ok=False)
        self.run_cli("complete", ok=False)
        self.assertEqual(self.run_cli("show")["phase"], "review")
        self.stub("gh", """echo '{"state":"MERGED","headRefName":"integration"}'""")
        self.assertEqual(self.run_cli(command)["phase"], "done")
