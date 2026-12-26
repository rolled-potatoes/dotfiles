#!/usr/bin/env bash
# Shared staged installer implementation. This file is sourced by bin scripts.

BREW_PREFIX=/opt/homebrew
BREW_BIN="$BREW_PREFIX/bin/brew"
MANAGED_BEGIN='# >>> dotfiles managed environment >>>'
MANAGED_END='# <<< dotfiles managed environment <<<'
STOW_IGNORE_ARGS=(
  --ignore='(^|/)\.DS_Store$' --ignore='(^|/)automatic_backups($|/)'
  --ignore='(^|/)node_modules($|/)' --ignore='(^|/)bun\.lock$'
  --ignore='(^|/)package-lock\.json$'
)

say() { printf '%s\n' "$*"; }
warn() { printf 'Warning: %s\n' "$*" >&2; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }
run() { if ((DRY_RUN)); then printf '+ '; printf '%q ' "$@"; printf '\n'; else "$@"; fi; }

require_apple_silicon_macos() {
  [[ $(uname -s) == Darwin ]] || fail 'This installer supports macOS only.'
  [[ $(uname -m) == arm64 ]] || fail 'This installer supports Apple Silicon (arm64) macOS only.'
}
check_command_line_tools() {
  if ! xcode-select -p >/dev/null 2>&1; then
    say "Xcode Command Line Tools are required. Starting Apple's installer..."
    ((DRY_RUN)) || xcode-select --install || true
    fail 'Complete Command Line Tools installation, then rerun ./bin/bootstrap.'
  fi
}
check_network() {
  command -v curl >/dev/null || fail 'curl is required to bootstrap Homebrew.'
  curl --fail --silent --show-error --head --max-time 10 https://brew.sh/ >/dev/null || fail 'Cannot reach https://brew.sh/. Check network, proxy, VPN, or TLS, then retry.'
}
preflight() {
  say '==> 1/8 Preflight'; require_apple_silicon_macos; check_command_line_tools
  ((VERIFY_ONLY)) || check_network
  report_pending_targets
  say "Platform: Apple Silicon macOS; CLT: $(xcode-select -p)"
}
report_pending_targets() {
  local target kind
  for target in "$HOME/.zprofile" "$HOME/.zshrc" "${XDG_CONFIG_HOME:-$HOME/.config}/mise/config.toml" "$HOME/.oh-my-zsh" "$HOME/.config/ghostty" "$HOME/.config/nvim" "$HOME/.config/karabiner"; do
    if [[ -L $target ]]; then kind="symbolic link -> $(readlink "$target")"; elif [[ -d $target ]]; then kind='directory'; elif [[ -f $target ]]; then kind='file'; else kind='absent'; fi
    say "Inspect target: $target ($kind)"
  done
}
activate_brew() {
  [[ -x $BREW_BIN ]] || fail "Homebrew not found at $BREW_BIN. Run /opt/homebrew/bin/brew doctor and retry."
  eval "$("$BREW_BIN" shellenv)"
  command -v brew >/dev/null || fail 'Homebrew shell environment could not be activated.'
}
bootstrap_homebrew() {
  say '==> 2/8 Homebrew bootstrap'
  if [[ ! -x $BREW_BIN ]]; then
    say "Homebrew is absent. Official installer will modify $BREW_PREFIX."
    if ((DRY_RUN)); then say '+ /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'; else /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"; fi
  else say "Homebrew already installed: $BREW_BIN"; fi
  activate_brew; say "Homebrew active: $(command -v brew)"
}
install_brew_packages() { say '==> 3/8 Homebrew packages'; activate_brew; run brew bundle install --file "$DOTFILES_DIR/Brewfile" --no-upgrade; }
bootstrap_neovim() {
  say '==> 7/8 Neovim plugins and tools'
  command -v nvim >/dev/null || fail 'Neovim is unavailable after Homebrew installation. Retry: brew install neovim'
  run nvim --headless '+Lazy! restore' '+Lazy! load mason-tool-installer.nvim' '+MasonToolsInstallSync' '+lua require("config.nvim-bootstrap").install_parsers()' +qa
}

backup_file_once() {
  local path=$1 backup
  [[ -e $path || -L $path ]] || return 0
  backup="${path}.dotfiles-backup-$(date +%Y%m%d%H%M%S)"
  say "Backup before managed update: $path -> $backup"; run cp -p "$path" "$backup"
}
replace_managed_block() {
  local file=$1 body=$2 temp
  mkdir -p "$(dirname "$file")"
  if [[ ! -e $file ]]; then say "Create shell startup file: $file"; ((DRY_RUN)) || : > "$file"; fi
  grep -Fq "$MANAGED_BEGIN" "$file" 2>/dev/null || backup_file_once "$file"
  say "Update managed shell block: $file"; ((DRY_RUN)) && return 0
  temp="$(mktemp "${TMPDIR:-/tmp}/dotfiles-zsh.XXXXXX")"
  awk -v begin="$MANAGED_BEGIN" -v end="$MANAGED_END" '$0 == begin {skip=1;next} $0 == end {skip=0;next} !skip {print}' "$file" > "$temp"
  { cat "$temp"; [[ -s $temp ]] && printf '\n'; printf '%s\n%s\n%s\n' "$MANAGED_BEGIN" "$body" "$MANAGED_END"; } > "${temp}.new"
  mv "${temp}.new" "$file"; rm -f "$temp"
}
configure_mise() {
  say '==> 4/8 mise runtimes'; activate_brew; command -v mise >/dev/null || fail 'mise unavailable after Homebrew installation. Retry: brew install mise'
  local node_version python_version config
  node_version="$(mise latest node)" || fail 'Could not resolve latest stable Node.js. Check network and retry.'
  python_version="$(mise latest python)" || fail 'Could not resolve latest stable Python. Check network and retry.'
  config="${XDG_CONFIG_HOME:-$HOME/.config}/mise/config.toml"
  say "Global mise versions to pin: node@$node_version, python@$python_version"
  if [[ -f $config ]] && grep -Fqx "node = \"$node_version\"" "$config" && grep -Fqx "python = \"$python_version\"" "$config"; then
    say 'mise global versions already match; no configuration change needed.'
  else
    [[ -f $config ]] && backup_file_once "$config"
    run mise use --global "node@$node_version" "python@$python_version"
  fi
}
configure_zsh() {
  say '==> 5/8 zsh environment'
  replace_managed_block "$HOME/.zprofile" 'if [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
typeset -U path
path+=("$HOME/.local/bin")'
  replace_managed_block "$HOME/.zshrc" 'if ! command -v brew >/dev/null 2>&1 && [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
if command -v mise >/dev/null 2>&1; then
  eval "$(mise activate zsh)"
fi'
}
install_oh_my_zsh() {
  say '==> 5/8 oh-my-zsh'
  [[ -d $HOME/.oh-my-zsh ]] && { say "oh-my-zsh already present: $HOME/.oh-my-zsh"; return; }
  say 'Install official oh-my-zsh (non-interactive; existing .zshrc preserved).'
  if ((DRY_RUN)); then say '+ KEEP_ZSHRC=yes RUNZSH=no CHSH=no sh -c "curl .../ohmyzsh/.../install.sh" "" --unattended --keep-zshrc'; else KEEP_ZSHRC=yes RUNZSH=no CHSH=no sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" '' --unattended --keep-zshrc; fi
}
stow_package() {
  local package=$1 target=$2 mode=${3:-} source
  source="$DOTFILES_DIR/$package"
  local -a stow_options=(--restow "${STOW_IGNORE_ARGS[@]}")
  [[ $package == .codex ]] && stow_options+=('--ignore=^agents($|/)')
  [[ $mode == no-folding ]] && stow_options+=(--no-folding)
  [[ -d $source ]] || return 0
  if [[ -L $target ]]; then fail "$target is linked elsewhere. It will not be replaced; inspect and move it manually."; fi
  if [[ -e $target && ! -d $target ]]; then
    ((ALLOW_BACKUP)) || fail "$target is a file. It will not be overwritten; back it up or rerun with --backup."
    say "Backup conflicting file: $target -> ${target}.dotfiles-backup-<timestamp>"
    run mv "$target" "${target}.dotfiles-backup-$(date +%Y%m%d%H%M%S)"
  fi
  run mkdir -p "$target"; say "Stow $package into $target"
  if ((DRY_RUN)); then
    run stow "${stow_options[@]}" --target "$target" --dir "$DOTFILES_DIR" "$package"
  elif ! stow "${stow_options[@]}" --target "$target" --dir "$DOTFILES_DIR" "$package"; then
    fail "Stow conflict while linking $package. No files were overwritten; inspect the reported path, back it up, then rerun ./bin/bootstrap."
  fi
}
canonical_path() {
  local path=$1
  (cd -P "$(dirname "$path")" && printf '%s/%s\n' "$PWD" "$(basename "$path")")
}
linked_target_path() {
  local path=$1 link base
  link="$(readlink "$path")" || return 1
  if [[ $link == /* ]]; then
    canonical_path "$link"
  else
    base="$(cd -P "$(dirname "$path")" && pwd)"
    canonical_path "$base/$link"
  fi
}
remove_legacy_codex_links() {
  local legacy expected target
  for legacy in "$HOME/AGENTS.md" "$HOME/agents"; do
    [[ -L $legacy ]] || continue
    if [[ $legacy == */AGENTS.md ]]; then expected="$(canonical_path "$DOTFILES_DIR/.codex/AGENTS.md")"; else expected="$(canonical_path "$DOTFILES_DIR/.codex/agents")"; fi
    target="$(linked_target_path "$legacy")" || { warn "Cannot resolve legacy Codex link; leaving untouched: $legacy"; continue; }
    if [[ $target == "$expected" ]]; then
      say "Remove legacy Codex link: $legacy -> $target"
      run rm "$legacy"
    else
      warn "Legacy Codex path points elsewhere; leaving untouched: $legacy -> $target"
    fi
  done
}
normalize_agent_links() {
  # Stow rejects absolute links even when they point to this package.
  # Only convert exact source matches; unrelated links remain conflicts.
  local root="$HOME/.agents" path link source base relative prefix
  [[ -d $root && ! -L $root ]] || return 0
  while IFS= read -r -d '' path; do
    link="$(readlink "$path")"
    source="$DOTFILES_DIR/agents/.agents/${path#"$root/"}"
    [[ $link == /* && $link == "$source" && -e $source ]] || continue
    base="$(cd -P "$(dirname "$path")" && pwd)"
    prefix=''
    while [[ $source != "$base/"* && $base != / ]]; do
      base="$(dirname "$base")"
      prefix="../$prefix"
    done
    relative="$prefix${source#"${base%/}/"}"
    say "Normalize agent link: $path -> $relative"
    run ln -sfn "$relative" "$path"
  done < <(find "$root" -type l -print0)
}
remove_retired_agent_skill_links() {
  local provider skill path target expected
  # commit, create-pr and publish-changes moved into the go skill.
  for skill in create-prompt commit create-pr publish-changes; do
    expected="$(canonical_path "$DOTFILES_DIR/agents/.agents/skills/$skill")"
    for provider in .agents .claude .codex; do
      path="$HOME/$provider/skills/$skill"
      [[ -L $path ]] || continue
      target="$(linked_target_path "$path")" || {
        warn "Cannot resolve retired skill link; leaving untouched: $path"; continue;
      }
      if [[ $target == "$expected" ]]; then
        say "Remove retired skill link: $path -> $target"
        run rm "$path"
      else
        warn "Retired skill name points elsewhere; leaving untouched: $path -> $target"
      fi
    done
  done
}
verify_agent_skills() {
  local provider path failed=0
  for provider in .agents .claude .codex; do
    for path in "$HOME/$provider/skills/"*; do
      [[ -L $path || -L $path/SKILL.md ]] || continue
      if [[ ! -f $path/SKILL.md || ! -r $path/SKILL.md ]]; then
        warn "Skill entrypoint is missing or unreadable: $path/SKILL.md"
        failed=1
      fi
    done
  done
  ((failed == 0))
}
apply_agent_configuration() {
  local -a preview=()
  local mcp_mode=apply
  if ((DRY_RUN)); then preview+=(--dry-run); mcp_mode=plan; fi
  if ((DRY_RUN)); then
    agent_python render-agent-roles.py --check
  else
    agent_python render-agent-roles.py
  fi
  agent_python prepare-agent-role-links.py --home "$HOME" ${preview[@]+"${preview[@]}"}
  run mkdir -p "$HOME/.agents/references" "$HOME/.agents/scripts" "$HOME/.codex" "$HOME/.claude" "$HOME/.gemini/config"
  remove_retired_agent_skill_links
  configure_shared_skills apply
  normalize_agent_links
  if ((${AGENTS_ONLY:-0})); then
    # The focused installer skips skills (handled by configure_shared_skills) but installs scripts for hooks.
    (
      STOW_IGNORE_ARGS+=('--ignore=(^|/)skills($|/)')
      stow_package agents "$HOME"
    )
  else
    stow_package agents "$HOME"
  fi
  stow_package .codex "$HOME/.codex" no-folding
  stow_package .claude "$HOME/.claude" no-folding
  stow_package .gemini "$HOME/.gemini" no-folding
  agent_python install-claude-instructions.py --home "$HOME" ${preview[@]+"${preview[@]}"}
  agent_python configure-codex-agents.py "$HOME/.codex/config.toml" "$DOTFILES_DIR/.codex/agents" "$DRY_RUN"
  configure_provider_mcp "$mcp_mode"
  remove_legacy_codex_links
  if ((${WITH_PASEO:-0})); then run node "$DOTFILES_DIR/scripts/configure-workboard-paseo.mjs" apply; fi
}

# Skills every provider needs to follow a go playbook. Codex reads ~/.agents/skills.
SHARED_SKILLS=(go workboard-dispatch workboard-register start-development interview-me quality-tune cleanup-worktree report-diagram)

configure_shared_skills() {
  local action=$1 skill source target role
  for skill in "${SHARED_SKILLS[@]}"; do
    source="$DOTFILES_DIR/agents/.agents/skills/$skill"
    for target in "$HOME/.agents/skills/$skill" "$HOME/.claude/skills/$skill"; do
      if [[ "$target/SKILL.md" -ef "$source/SKILL.md" ]]; then continue; fi
      if [[ $action == verify || -e $target || -L $target ]]; then
        warn "Check shared skill: $target"
        return 1
      fi
      run mkdir -p "$(dirname "$target")"
      run ln -s "$source" "$target"
    done
  done
  if [[ $action == verify ]]; then
    for role in secretary; do
      [[ "$HOME/.agents/references/workboard/$role.md" -ef "$DOTFILES_DIR/agents/.agents/references/workboard/$role.md" ]] || {
        warn "Missing Workboard role: $role"; return 1;
      }
    done
  fi
}

agent_python() {
  local script=$1
  shift
  if ((${AGENTS_ONLY:-0})); then
    python3 "$DOTFILES_DIR/scripts/$script" "$@"
  else
    mise exec -- python "$DOTFILES_DIR/scripts/$script" "$@"
  fi
}

configure_provider_mcp() {
  agent_python configure-paseo-mcp.py "$1" --provider codex --config "$HOME/.codex/config.toml" || return 1
  agent_python configure-paseo-mcp.py "$1" --provider claude --config "$HOME/.claude.json" || return 1
  agent_python configure-paseo-mcp.py "$1" --provider gemini --config "$HOME/.gemini/config/mcp_config.json"
}

verify_agent_configuration() {
  local shared="$DOTFILES_DIR/agents/.agents/AGENTS.md" role provider
  local gemini_plugin="$DOTFILES_DIR/.gemini/config/plugins/dotfiles-agents"
  local gemini_target="$HOME/.gemini/config/plugins/dotfiles-agents"
  agent_python render-agent-roles.py --check || return 1
  for provider in .agents .codex; do
    [[ "$HOME/$provider/AGENTS.md" -ef "$shared" ]] || { warn "Check $HOME/$provider/AGENTS.md"; return 1; }
  done
  [[ "$HOME/.agents/references/workflow.md" -ef "$DOTFILES_DIR/agents/.agents/references/workflow.md" ]] || {
    warn "Missing shared workflow reference: $HOME/.agents/references/workflow.md"; return 1;
  }
  agent_python install-claude-instructions.py --home "$HOME" --verify || return 1
  for role in "$DOTFILES_DIR"/.codex/agents/*.toml; do
    local target="$HOME/.codex/agents/${role##*/}"
    [[ ! -e $target && ! -L $target ]] || { warn "Duplicate Codex role path: $target"; return 1; }
  done
  for role in "$DOTFILES_DIR"/.claude/agents/*.md; do
    [[ "$HOME/${role#"$DOTFILES_DIR/"}" -ef "$role" ]] || { warn "Missing provider link for $role"; return 1; }
  done
  [[ "$HOME/.gemini/config/skills.json" -ef "$DOTFILES_DIR/.gemini/config/skills.json" ]] || {
    warn "Missing Gemini skills config: $HOME/.gemini/config/skills.json"; return 1;
  }
  for role in plugin.json hooks.json; do
    [[ "$gemini_target/$role" -ef "$gemini_plugin/$role" ]] || {
      warn "Missing Gemini plugin file: $gemini_target/$role"; return 1;
    }
  done
  [[ "$gemini_target/rules/AGENTS.md" -ef "$shared" ]] || {
    warn "Check $gemini_target/rules/AGENTS.md"; return 1;
  }
  for role in "$gemini_plugin"/agents/*.md; do
    [[ "$gemini_target/agents/${role##*/}" -ef "$role" ]] || {
      warn "Missing Gemini provider link for $role"; return 1;
    }
  done
  agent_python configure-codex-agents.py "$HOME/.codex/config.toml" "$DOTFILES_DIR/.codex/agents" check || return 1
  configure_provider_mcp check || return 1
  configure_shared_skills verify || return 1
  verify_agent_skills || return 1
  if ((${WITH_PASEO:-0})); then node "$DOTFILES_DIR/scripts/configure-workboard-paseo.mjs" verify; fi
}

apply_dotfiles() {
  say '==> 6/8 dotfiles'
  apply_agent_configuration
  stow_package ghostty "$HOME/.config/ghostty"; stow_package nvim "$HOME/.config/nvim"; stow_package karabiner "$HOME/.config/karabiner"
}
remove_retired_codex_command() {
  local legacy="$HOME/.local/bin/codex-token-usage" link
  [[ -L $legacy ]] || return 0; link="$(readlink "$legacy")"
  if [[ $link == *dotfiles/codex/.local/bin/codex-token-usage ]]; then say "Remove retired Codex usage link: $legacy -> $link"; run rm "$legacy"; else warn "Retired command name points elsewhere; leaving untouched: $legacy -> $link"; fi
}
verify_command() { command -v "$1" >/dev/null && say "PASS command: $1 ($(command -v "$1"))" || { warn "MISSING command: $1"; return 1; }; }
verify_app() { [[ -d "/Applications/$1.app" ]] && say "PASS app: $1 (/Applications/$1.app)" || { warn "MISSING app: $1"; return 1; }; }
verify_environment() {
  say '==> 8/8 verification'; require_apple_silicon_macos; activate_brew; local failed=0 cmd
  for cmd in brew mise node python zsh rg nvim lazygit codex; do verify_command "$cmd" || failed=1; done
  verify_agent_configuration || failed=1
  verify_app Ghostty || failed=1
  mise current node >/dev/null 2>&1 || { warn 'mise Node.js is not active'; failed=1; }; mise current python >/dev/null 2>&1 || { warn 'mise Python is not active'; failed=1; }
  if /bin/zsh -lic 'command -v brew >/dev/null && command -v mise >/dev/null && command -v node >/dev/null && command -v python >/dev/null'; then say 'PASS new login zsh: brew, mise, node, python'; else warn 'New login zsh could not initialize required commands'; failed=1; fi
  if /bin/zsh -ic 'command -v brew >/dev/null && command -v mise >/dev/null && command -v node >/dev/null && command -v python >/dev/null'; then say 'PASS new interactive zsh: brew, mise, node, python'; else warn 'New interactive zsh could not initialize required commands'; failed=1; fi
  if DOTFILES_NVIM_VERIFY=1 nvim --headless '+lua require("config.nvim-bootstrap").verify()' +qa; then say 'PASS Neovim plugins, parsers, and Mason tools'; else warn 'Neovim plugins, parsers, or Mason tools are incomplete'; failed=1; fi
  [[ ! -e $DOTFILES_DIR/codex/.local/bin/codex-token-usage ]] || { warn 'Retired Codex usage implementation remains'; failed=1; }
  if ! command -v rg >/dev/null; then
    warn 'Cannot inspect retired references because rg is unavailable'; failed=1
  elif rg -n -i 'codex[-_ ]?(token[-_ ]?)?usage' "$DOTFILES_DIR" -g '!/.git/**' -g '!scripts/bootstrap-lib.sh' -g '!tests/test_bootstrap_static.sh' >/dev/null 2>&1; then
    warn 'Retired Codex usage references remain'; failed=1
  else
    say 'PASS retired Codex usage references: none outside removal guard'
  fi
  ((failed == 0)) || fail 'Verification failed. Resolve warnings, then run ./bin/verify.'
}
