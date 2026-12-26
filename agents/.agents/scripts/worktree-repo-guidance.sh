#!/usr/bin/env bash
# Claude Code PostToolUse(Bash) 및 Antigravity(Gemini) PostToolUse/PreInvocation 훅.
# `git worktree add`로 만든 워크트리의 저장소 지침과 스킬 목록을 에이전트 컨텍스트에 넣는다.
# 세션 시작 디렉터리 밖에 만든 워크트리는 지침·스킬이 자동 로드되지 않을 수 있기 때문이다.
# 어떤 경우에도 도구 실행을 막지 않도록 실패하면 조용히 종료한다.

set -u
export LC_ALL=en_US.UTF-8

mode="claude"
case "${1:-}" in
  --gemini-post-tool) mode="gemini-post-tool" ;;
  --gemini-pre-invocation) mode="gemini-pre-invocation" ;;
  ""|--claude) mode="claude" ;;
  *) exit 0 ;;
esac

finish_empty() {
  if [ "$mode" != "claude" ]; then
    printf '{}\n'
  fi
  exit 0
}

command -v jq >/dev/null 2>&1 || finish_empty

input=$(cat)

pending_file_path() {
  local artifact_dir conversation_id safe_id
  artifact_dir=$(jq -r '.artifactDirectoryPath // empty' <<<"$input")
  if [ -n "$artifact_dir" ]; then
    printf '%s/scratch/.worktree-guidance-pending\n' "$artifact_dir"
    return 0
  fi
  conversation_id=$(jq -r '.conversationId // empty' <<<"$input")
  safe_id=${conversation_id//[^A-Za-z0-9_-]/}
  [ -n "$safe_id" ] || return 1
  printf '%s/agy-worktree-guidance-%s\n' "${TMPDIR:-/tmp}" "$safe_id"
}

if [ "$mode" = "gemini-pre-invocation" ]; then
  pending_file=$(pending_file_path) || finish_empty
  [ -s "$pending_file" ] || finish_empty
  context=$(cat "$pending_file") || finish_empty
  rm -f "$pending_file"
  [ -n "$context" ] || finish_empty
  jq -n --arg msg "$context" '{injectSteps: [{systemMessage: {systemMessage: $msg}}]}'
  exit 0
fi

if [ "$mode" = "gemini-post-tool" ]; then
  command_text=$(jq -r '.toolCall.args.CommandLine // .tool_input.command // empty' <<<"$input")
else
  command_text=$(jq -r '.tool_input.command // empty' <<<"$input")
fi
session_cwd=$(jq -r '.cwd // empty' <<<"$input")

case "$command_text" in
  *"worktree add"*) ;;
  *) finish_empty ;;
esac

# 명령에서 `git [-C <dir>] worktree add [옵션] <경로>`의 경로를 찾는다.
# 단순한 공백 분리라 따옴표 안 공백이 있는 경로는 놓칠 수 있다. 놓치면 아무것도 출력하지 않는다.
worktree_path=""
git_dir_option=""
read -r -a tokens <<<"$command_text"
count=${#tokens[@]}
i=0
while [ "$i" -lt "$count" ]; do
  token=${tokens[$i]}
  if [ "$token" = "-C" ] && [ $((i + 1)) -lt "$count" ]; then
    git_dir_option=${tokens[$((i + 1))]}
  fi
  if [ "$token" = "worktree" ] && [ "${tokens[$((i + 1))]:-}" = "add" ]; then
    j=$((i + 2))
    while [ "$j" -lt "$count" ]; do
      option=${tokens[$j]}
      case "$option" in
        -b|-B|--reason|--orphan) j=$((j + 2)) ;;
        -*) j=$((j + 1)) ;;
        "&&"|";"|"||"|"|") break ;;
        *) worktree_path=$option; break ;;
      esac
    done
    break
  fi
  i=$((i + 1))
done

[ -n "$worktree_path" ] || finish_empty
worktree_path=${worktree_path%\"}; worktree_path=${worktree_path#\"}
worktree_path=${worktree_path%\'}; worktree_path=${worktree_path#\'}
worktree_path=${worktree_path/#\~/$HOME}

case "$worktree_path" in
  /*) ;;
  *)
    base=${session_cwd:-$PWD}
    if [ -n "$git_dir_option" ]; then
      case "$git_dir_option" in
        /*) base=$git_dir_option ;;
        *) base="$base/$git_dir_option" ;;
      esac
    fi
    worktree_path="$base/$worktree_path"
    ;;
esac

[ -d "$worktree_path" ] || finish_empty
worktree_path=$(cd "$worktree_path" && pwd -P) || finish_empty

guidance=""
for file in AGENTS.md GEMINI.md CLAUDE.md CLAUDE.local.md .claude/CLAUDE.md; do
  [ -f "$worktree_path/$file" ] && guidance+="- $worktree_path/$file"$'\n'
done
for rules_dir in .agents/rules .claude/rules; do
  [ -d "$worktree_path/$rules_dir" ] || continue
  while IFS= read -r rule; do
    guidance+="- $rule"$'\n'
  done < <(find "$worktree_path/$rules_dir" -name '*.md' -type f | sort)
done

skills=""
for skill_root in .claude/skills .agents/skills; do
  [ -d "$worktree_path/$skill_root" ] || continue
  for skill_file in "$worktree_path/$skill_root"/*/SKILL.md; do
    [ -f "$skill_file" ] || continue
    name=$(awk '/^---/{n++; next} n==1 && /^name:/{sub(/^name:[ ]*/, ""); print; exit}' "$skill_file")
    description=$(awk '/^---/{n++; next} n==1 && /^description:/{sub(/^description:[ ]*/, ""); print; exit}' "$skill_file")
    skills+="- ${name:-$(basename "$(dirname "$skill_file")")}: ${description:0:200} ($skill_file)"$'\n'
  done
done

[ -n "$guidance$skills" ] || finish_empty

context="새 워크트리 $worktree_path 의 저장소 지침과 스킬이다. 이 워크트리에서 계획하거나 수정하기 전에 지침 파일을 모두 읽고, 작업에 맞는 스킬은 SKILL.md를 읽어 따른다. 세션 시작 디렉터리 밖이라 자동 로드되지 않았을 수 있다."
[ -n "$guidance" ] && context+=$'\n\n지침 파일:\n'"$guidance"
[ -n "$skills" ] && context+=$'\n저장소 스킬:\n'"$skills"

if [ "$mode" = "gemini-post-tool" ]; then
  if pending_file=$(pending_file_path); then
    mkdir -p "$(dirname "$pending_file")"
    tmp_file=$(mktemp "$(dirname "$pending_file")/.worktree-guidance.XXXXXX") && {
      printf '%s\n' "$context" > "$tmp_file" && mv "$tmp_file" "$pending_file" || rm -f "$tmp_file"
    }
  fi
  printf '{}\n'
  exit 0
fi

jq -n --arg context "$context" \
  '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: $context}}'
