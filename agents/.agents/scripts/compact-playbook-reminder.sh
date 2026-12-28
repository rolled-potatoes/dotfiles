#!/usr/bin/env bash
# Claude Code SessionStart(compact) 훅.
# 컴팩트하면 파일로 읽은 go·playbook·보드 규칙이 요약에 섞여 사라지므로 다시 읽으라고 알린다.
# go를 쓰지 않은 세션에는 아무것도 출력하지 않고, 실패해도 세션을 막지 않는다.

set -u
export LC_ALL=en_US.UTF-8

command -v jq >/dev/null 2>&1 || exit 0
input=$(cat)
[ "$(jq -r '.source // empty' <<<"$input" 2>/dev/null)" = "compact" ] || exit 0
transcript=$(jq -r '.transcript_path // empty' <<<"$input" 2>/dev/null)
[ -f "$transcript" ] || exit 0

# 지침 본문에도 go 경로가 나오므로 에이전트가 실제로 호출한 도구의 입력만 본다.
calls=$(grep -F '"type":"tool_use"' "$transcript" \
  | jq -r 'select(.type == "assistant") | .message.content[]? | select(.type == "tool_use") | .input | tostring' 2>/dev/null)
playbooks=$(grep -oE 'playbooks/[a-z-]+\.md' <<<"$calls" | awk '!seen[$0]++')
if [ -z "$playbooks" ]; then
  grep -qE 'skills/go/SKILL\.md|"skill":"go"' <<<"$calls" || exit 0
fi

go_dir="$HOME/.agents/skills/go"
context="대화가 컴팩트되어 앞서 읽은 작업 절차가 남아 있지 않을 수 있다. 작업을 이어가기 전에 다음을 다시 읽고 멈춘 단계부터 이어간다."
context+=$'\n'"- $go_dir/SKILL.md"
if [ -n "$playbooks" ]; then
  context+=$'\n'"- 이 세션에서 읽은 playbook(읽은 순서) 중 현재 작업에 해당하는 것:"
  while IFS= read -r playbook; do
    context+=$'\n'"  - $go_dir/$playbook"
  done <<<"$playbooks"
fi
context+=$'\n'"- 워크보드 카드에 연결된 작업이면 $go_dir/references/board.md 와 카드의 마지막 리포트·결정. 사용자에게 물을 것은 '내 결정'에 올린다."

jq -n --arg context "$context" \
  '{hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $context}}'
