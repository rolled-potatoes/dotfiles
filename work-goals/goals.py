#!/usr/bin/env python3
"""목표별 명세와 실행 기록. 각 명령은 한 SQLite 트랜잭션으로 처리한다."""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list")
    for name, fields in {
        "create": ["title", "agent"], "show": [], "plan": ["key", "title"],
        "report": ["key", "result"], "ask": ["key", "question", "impact"],
        "decide": ["key", "decision", "reason"], "approve": ["file", "branch"],
        "replan": ["reason"], "dispatch": ["revision"], "begin": ["revision"],
        "task": ["key", "title", "criteria"], "claim": ["key", "worker"],
        "review": ["url", "verification"], "deliver": ["result", "verification"],
        "merged": [], "complete": [],
    }.items():
        sub = commands.add_parser(name)
        sub.add_argument("id")
        for field in fields:
            if name == "create" and field == "agent":
                sub.add_argument(field, nargs="?", default=os.environ.get("WORK_GOALS_AGENT"))
            else:
                sub.add_argument(field)
        if name == "task":
            sub.add_argument("--after", action="append", default=[])
        if name == "create":
            sub.add_argument("--kind", choices=["code", "artifact"], default="code")
    return p


def change(g, a):
    phase = g["phase"]
    action = a.cmd
    plans, tasks, questions = g["plans"], g["tasks"], g["questions"]
    detail = {}
    if action in ("plan", "task"):
        planning = action == "plan"
        rows = plans if planning else tasks
        require(phase == ("planning" if planning else "running"), "현재 단계에서 배정할 수 없습니다.")
        require(a.key not in rows, "이미 등록한 항목입니다.")
        row = {"title": a.title, "result": "", "worker": ""}
        if not planning:
            require(all(k in tasks for k in a.after), "선행 작업을 먼저 등록하세요.")
            row.update(criteria=a.criteria, after=a.after)
        rows[a.key] = row
    elif action == "claim":
        require(phase == "running", "위임된 목표에서만 개발을 시작합니다.")
        row = tasks[a.key]
        require(not row["worker"] and not row["result"], "이미 배정한 작업입니다.")
        require(all(tasks[k]["result"] for k in row["after"]), "선행 작업 결과가 필요합니다.")
        row["worker"] = a.worker
    elif action == "report":
        require(phase in ("planning", "running"), "결과를 제출할 단계가 아닙니다.")
        row = (plans if phase == "planning" else tasks)[a.key]
        require(phase == "planning" or row["worker"], "먼저 작업을 배정하세요.")
        row["result"] = a.result
    elif action == "ask":
        require(phase not in ("review", "done"), "이미 제출한 목표입니다.")
        require(a.key not in questions, "이미 열린 질문입니다.")
        questions[a.key] = {"question": a.question, "impact": a.impact}
    elif action == "decide":
        detail.update(questions.pop(a.key))
    elif action == "approve":
        require(phase == "planning" and not questions, "기획을 마치고 열린 질문을 결정하세요.")
        require(all(row["result"] for row in plans.values()), "미완료 기획이 있습니다.")
        content = Path(a.file).read_text().strip()
        require(content, "명세가 비어 있습니다.")
        g["revisions"].append({"spec": content, "branch": a.branch})
        g["phase"] = "ready"
    elif action == "replan":
        require(phase in ("ready", "running"), "현재 단계에서 재기획할 수 없습니다.")
        require(all(row["result"] for row in tasks.values()), "진행 중인 담당을 회수하고 결과를 기록하세요.")
        detail["previousTasks"] = tasks
        g.update(phase="planning", tasks={})
    elif action == "dispatch":
        require(phase == "ready" and not questions, "지금 위임할 수 없는 목표입니다.")
        require(int(a.revision) == len(g["revisions"]), "명세 판본이 변경됐습니다.")
        g["phase"] = "queued"
    elif action == "begin":
        require(not questions, "열린 질문을 먼저 결정하세요.")
        require(phase == "queued" and int(a.revision) == len(g["revisions"]), "이미 시작했거나 유효하지 않은 실행 요청입니다.")
        g["phase"] = "running"
    elif action in ("review", "deliver"):
        require(phase == "running" and not questions and tasks and all(r["result"] for r in tasks.values()), "질문과 하위 작업을 먼저 마치세요.")
        require((action == "review") == (g["kind"] == "code"), "목표 유형과 제출물이 다릅니다.")
        if action == "review":
            require(re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9]\d*", a.url), "GitHub PR 주소가 필요합니다.")
            pr = pr_info(a.url)
            require(pr["state"] == "OPEN" and pr["headRefName"] == g["revisions"][-1]["branch"], "열린 통합 브랜치 PR을 확인하세요.")
        g.update(phase="review",
                 result=a.url if action == "review" else a.result, verification=a.verification)
    elif action in ("complete", "merged"):
        require(phase == "review", "결과와 검증 근거를 먼저 제출하세요.")
        require(action == "complete" or g["kind"] == "code", "병합 확인은 코드 목표에서만 가능합니다.")
        if g["kind"] == "code":
            require(pr_info(g["result"])["state"] == "MERGED", "PR을 병합한 뒤 완료 처리하세요.")
        g["phase"] = "done"
    return detail


def pr_info(url):
    output = subprocess.check_output(["gh", "pr", "view", url, "--json", "state,headRefName"], timeout=20, text=True)
    return json.loads(output)


def execute(db, a):
    db.execute("CREATE TABLE IF NOT EXISTS goals (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
    if a.cmd == "list":
        return [json.loads(body) for body, in db.execute("SELECT body FROM goals ORDER BY rowid DESC")]
    db.execute("BEGIN IMMEDIATE")
    record = db.execute("SELECT body FROM goals WHERE id=?", (a.id,)).fetchone()
    if a.cmd == "create":
        require(a.agent, "목표 메인의 Paseo 에이전트 ID가 필요합니다.")
        require(not record, "이미 존재하는 목표입니다.")
        g = dict(id=a.id, title=a.title, agent=a.agent, kind=a.kind, phase="planning",
                 revisions=[], plans={}, tasks={}, questions={}, events=[], result="", verification="")
        detail = {}
    else:
        require(record, "목표를 찾지 못했습니다.")
        g = json.loads(record[0])
        if a.cmd == "show":
            return g
        actor = os.environ.get("WORK_GOALS_AGENT")
        require(not actor or actor == g["agent"] or a.cmd == "dispatch", "목표의 메인 대화에서 기록하세요.")
        if a.cmd == "complete" and g["phase"] == "done":
            return g
        detail = change(g, a)
    fields = {k: v for k, v in vars(a).items() if k not in ("cmd", "id", "file")}
    g["events"].append(dict(action=a.cmd, at=datetime.now(timezone.utc).isoformat(),
                            revision=len(g["revisions"]), fields={**fields, **detail}))
    db.execute("INSERT OR REPLACE INTO goals VALUES (?,?)", (a.id, json.dumps(g, ensure_ascii=False)))
    db.commit()
    return g


def main():
    a = parser().parse_args()
    for value in vars(a).values():
        if isinstance(value, str):
            require(value.strip(), "빈 값을 입력할 수 없습니다.")
    directory = Path(os.environ.get("WORK_GOALS_HOME", Path.home() / ".local/state/work-goals"))
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with sqlite3.connect(directory / "goals.db", timeout=25) as db:
        result = execute(db, a)
    if a.cmd == "dispatch":
        prompt = (f"목표 {a.id!r}의 확정 명세 v{a.revision} 실행 요청입니다. "
                  f"목표 도구 show로 기록을 읽고 begin으로 실행을 인수하세요. "
                  "이미 시작했다면 중복 배정하지 마세요. 운영 지침에 따라 하위 작업과 검증을 진행하세요.")
        try:
            paseo = shutil.which("paseo") or str(Path.home() / ".local/bin/paseo")
            subprocess.run([paseo, "agent", "send", "--behavior", "queue", "--no-wait",
                            "--", result["agent"], prompt], check=True, timeout=20, stdout=sys.stderr)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("전달 여부를 확인하세요. 메인 대화에서 show 후 begin으로 같은 요청을 인수할 수 있습니다.") from error
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(str(error))
