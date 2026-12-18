#!/usr/bin/env bash
# Claude Code PostToolUse(Bash) 훅.
# `git worktree add`로 만든 워크트리의 저장소 지침과 스킬 목록을 에이전트 컨텍스트에 넣는다.
# 세션 시작 디렉터리 밖에 만든 워크트리는 지침·스킬이 자동 로드되지 않을 수 있기 때문이다.
# 어떤 경우에도 도구 실행을 막지 않도록 실패하면 조용히 종료한다.

set -u
export LC_ALL=en_US.UTF-8
command -v jq >/dev/null 2>&1 || exit 0

input=$(cat)
command_text=$(jq -r '.tool_input.command // empty' <<<"$input")
session_cwd=$(jq -r '.cwd // empty' <<<"$input")

case "$command_text" in
  *"worktree add"*) ;;
  *) exit 0 ;;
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

[ -n "$worktree_path" ] || exit 0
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

[ -d "$worktree_path" ] || exit 0
worktree_path=$(cd "$worktree_path" && pwd -P) || exit 0

guidance=""
for file in AGENTS.md CLAUDE.md CLAUDE.local.md .claude/CLAUDE.md; do
  [ -f "$worktree_path/$file" ] && guidance+="- $worktree_path/$file"$'\n'
done
if [ -d "$worktree_path/.claude/rules" ]; then
  while IFS= read -r rule; do
    guidance+="- $rule"$'\n'
  done < <(find "$worktree_path/.claude/rules" -name '*.md' -type f | sort)
fi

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

[ -n "$guidance$skills" ] || exit 0

context="새 워크트리 $worktree_path 의 저장소 지침과 스킬이다. 이 워크트리에서 계획하거나 수정하기 전에 지침 파일을 모두 읽고, 작업에 맞는 스킬은 SKILL.md를 읽어 따른다. 세션 시작 디렉터리 밖이라 자동 로드되지 않았을 수 있다."
[ -n "$guidance" ] && context+=$'\n\n지침 파일:\n'"$guidance"
[ -n "$skills" ] && context+=$'\n저장소 스킬:\n'"$skills"

jq -n --arg context "$context" \
  '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: $context}}'
