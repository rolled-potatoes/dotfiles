# dotfiles

Apple Silicon macOS에서 개발 환경과 개인 설정을 안전하게 복원하는 저장소다. 새 Mac과 이미 사용 중인 Mac 모두 같은 진입점을 사용하며, 설치·셸 초기화·런타임·링크·검증을 단계적으로 처리한다.

지원 대상은 Apple Silicon(`arm64`) macOS뿐이다. Intel Mac, Linux는 의도적으로 실패한다.

## 빠른 시작

Xcode Command Line Tools 설치가 끝난 뒤 저장소를 복제하고 실행한다.

```bash
git clone git@github.com:rolled-potatoes/dotfiles.git ~/dotfiles
cd ~/dotfiles
./install.sh
```

`install.sh`는 호환용 이름이며 실제 단일 진입점은 `./bin/bootstrap`이다. 먼저 바뀔 항목만 보려면 다음을 사용한다.

```bash
./bin/bootstrap --dry-run
```

기존 환경에서도 같은 명령을 다시 실행한다. 설치된 Homebrew 패키지, 올바른 링크, 같은 mise 버전, 기존 관리 블록은 변경하지 않는다.

## 실행 흐름

1. **사전 점검** — Apple Silicon macOS, Xcode Command Line Tools, 네트워크를 확인한다. CLT가 없으면 Apple 설치 UI를 열고 중단한다. 완료 후 같은 명령을 재실행한다.
2. **Homebrew 부트스트랩** — `/opt/homebrew/bin/brew`가 없을 때만 [공식 설치 명령](https://brew.sh/)을 사용한다. 현재 프로세스에서 `brew shellenv`를 적용하고, 새 zsh 세션을 위한 관리 블록도 추가한다.
3. **Homebrew 패키지** — [Brewfile](/Users/rolled-potatoes/dotfiles/Brewfile)의 CLI/cask를 `brew bundle install --no-upgrade`로 설치한다. Node.js/Python은 Brewfile에 넣지 않는다.
4. **mise** — `mise latest`로 당시의 안정 버전을 확인해 전역 `node`와 `python`을 명시 버전으로 고정한다. 프로젝트의 `mise.toml`, `.tool-versions`, 기타 런타임 설정은 변경하지 않으며 해당 프로젝트 설정이 우선한다.
5. **zsh 및 oh-my-zsh** — `.zprofile`과 `.zshrc`의 작은 marker 블록으로 Homebrew와 mise를 활성화한다. oh-my-zsh는 Homebrew가 아닌 공식 설치기를 `--unattended --keep-zshrc`로 실행하므로 기존 `.zshrc`를 교체하지 않고, 기본 로그인 셸도 변경하지 않는다.
6. **dotfile 연결** — GNU Stow로 공통 지침과 Codex·Claude 역할, Ghostty, Neovim, Karabiner 설정을 연결한다.
7. **Neovim 복원** — lazy.nvim 잠금 파일의 플러그인 revision을 복원하고, Mason 도구와 Treesitter parser 설치가 완료될 때까지 기다린다.
8. **검증** — 현재 셸과 새 login zsh, Neovim parser와 Mason 포매터를 점검한다.

## Paseo에서 Codex와 Claude 사용

같은 머신에 설치된 Codex와 Claude Code가 전역 지침과 역할 11개를 공유한다. 필요한 런타임은 Python 3.11 이상과 GNU Stow다. 사용자 설정을 적용할 때는 링크가 계속 유효하도록 유지할 체크아웃에서 실행한다.

```bash
./install.sh --agents-only --dry-run
./install.sh --agents-only
./install.sh --agents-only --verify-only
```

- 전역 지침은 `agents/.agents/AGENTS.md`에서 수정한다. Codex는 심볼릭 링크로, Claude는 사용자 `CLAUDE.md`의 import로 같은 파일을 읽는다.
- 역할 본문은 `agent-roles/`에서 수정한다. `python3 scripts/render-agent-roles.py`가 두 프로바이더의 파일을 생성하며 일반 설치에도 이 단계가 포함된다. 원본과 생성 결과를 함께 버전 관리한다. Codex에는 실제 TOML 경로를 등록하고 Claude의 역할 모델과 effort는 `agent-roles/providers.toml`의 `[claude]`에서 정한다.
- Notion과 Atlassian은 사용자 범위 MCP 등록을 확인한다. OAuth 인증은 각 프로바이더에서 수행한다. `node_repl`은 머신에 설치된 호스트 런타임의 연결 상태를 따로 확인한다.
- Claude에서 컴팩트한 뒤 `go`와 playbook을 다시 읽게 하려면 `~/.claude/settings.json`의 `hooks.SessionStart` 배열에 아래 항목을 더한다. 설치기는 이 파일을 고치지 않는다.

  ```json
  {
    "matcher": "compact",
    "hooks": [
      {
        "type": "command",
        "command": "h=\"$HOME/.agents/scripts/compact-playbook-reminder.sh\"; if [ -x \"$h\" ]; then \"$h\"; else cat >/dev/null; fi",
        "timeout": 10
      }
    ]
  }
  ```

- 검증 명령은 로컬 등록 상태를 확인한다. 실제 호출은 Paseo에서 각 프로바이더로 새 대화를 열고 대표 리뷰어 위임, 조정자의 전문가 위임, MCP 읽기를 실행해 확인한다.

## 워크보드와 Paseo 비서 설치

Codex와 Claude의 비서 지침과 `go`, `workboard-dispatch`, `workboard-register` 등의 Skill은 `./install.sh --agents-only`로 연결한다. 로컬 Paseo에서 비서 Bot까지 사용할 때는 다음 명령을 실행한다.

```bash
./install.sh --agents-only --with-paseo --dry-run
WORKBOARD_SOURCE=/absolute/path/to/work-board ./install.sh --agents-only --with-paseo
./install.sh --agents-only --with-paseo --verify-only
```

- Paseo 로컬 데몬을 시작하고 신뢰 플러그인과 에이전트용 Paseo 도구를 활성화한다. Node.js와 npm, Paseo CLI가 필요하다. 사용할 Codex·Claude 계정은 해당 머신에서 로그인한다.
- 새 머신에는 work-board 저장소를 먼저 체크아웃한다. `WORKBOARD_SOURCE`는 Workboard CLI·실행기 또는 플러그인 설치가 필요할 때 사용할 체크아웃이다. 정상 설치된 머신에서는 생략할 수 있다. 설치기는 Workboard의 `install.sh --paseo`를 호출하고, Paseo Bots가 없으면 지정된 Git 판본을 설치한다.
- 비서 Bot은 이름으로 찾는다. 다시 실행하면 역할 지침 등 관리 대상 필드만 맞춘다. 이전에 설치한 PO·작업자 프로필 4개는 고정 ID로 찾아 제거한다. 기존 Bot의 대화, 메모리, 모델 선택과 다른 이름의 Bot은 보존한다.
- 검증은 두 프로바이더의 비서 지침·Skill 연결, Workboard CLI와 플러그인, 비서 Bot의 설정을 확인한다. 실제 동작은 비서에게 작은 업무를 맡겨 카드가 생기고 메인 세션이 연결되는지로 확인한다.
- 에이전트에게 맡길 때는 “이 체크아웃에서 워크보드와 Paseo 비서 설치를 미리 확인하고 적용한 뒤 검증해 줘. work-board 경로는 …야”라고 요청한다. 새 설정을 직접 만드는 대신 위 설치 명령을 사용한다.

## Homebrew 관리 항목

다음은 Homebrew로 관리한다.

- CLI: `ripgrep`, `neovim`, `tree-sitter-cli`, `zsh`, `lazygit`, `mise`, `stow`, `git`
- 앱/cask: `ghostty`, `codex`, `karabiner-elements`, `font-cascadia-code`, `font-d2coding`

Codex는 Homebrew formula가 아니라 cask다. Ghostty와 Karabiner는 GUI 앱이므로 설치 뒤 최초 실행·권한 부여는 사용자가 해야 한다. Codex의 로그인, OAuth, API key와 MCP 인증도 자동화하지 않는다.

## 기존 파일과 충돌

스크립트는 수정 전 대상과 영향을 출력한다.

- `.zprofile`, `.zshrc`, mise 전역 설정은 처음 관리 블록/버전을 추가하기 전에 타임스탬프 백업을 만든다. 이후에는 marker 블록만 재작성한다.
- 올바른 Stow 링크는 그대로 둔다.
- `~/.agents` 안에서 이 저장소의 동일한 원본을 가리키는 절대경로 링크는 Stow가 처리할 수 있는 상대경로 링크로 정리한다. `references/development`와 `references/planning`도 연결하며, 다른 원본을 가리키는 링크는 보존하고 충돌로 처리한다.
- 일반 파일 또는 다른 위치를 향한 심볼릭 링크는 덮어쓰지 않고 중단한다. 파일 충돌을 검토한 뒤 `--backup`으로 실행하면 백업한 다음 교체할 수 있다.
- 기존 `~/.oh-my-zsh`는 재설치하지 않는다. 기존 `.zshrc`는 공식 installer의 `--keep-zshrc`로 보존한다.
- 과거 Codex 보조 명령 링크는 이 저장소의 과거 구현을 가리킬 때만 제거한다. 다른 명령을 가리키면 경고만 내고 보존한다.
- Codex 전역 지침을 `~/.codex/AGENTS.md`에 연결하고, `~/.codex/config.toml`의 관리 구간에 실제 역할 파일 경로를 등록한다. 기존 설정을 보존하고 변경 전 백업하며, 같은 이름의 개인 역할 설정이 있으면 등록을 중단한다.

충돌을 직접 해결한 뒤에는 같은 명령을 재실행한다.

```bash
./bin/bootstrap
```

## 검증과 문제 해결

설치 뒤 또는 진단만 필요할 때 실행한다.

```bash
./bin/verify
```

성공 시 `brew`, `mise`, `node`, `python`, `zsh`, `rg`, `nvim`, `lazygit`, `codex`, 새 login zsh, Treesitter parser와 Mason 포매터를 확인한다. Ghostty는 CLI 대신 `/Applications/Ghostty.app` bundle 존재를 확인한다.

- 네트워크 오류: VPN/프록시/TLS를 확인한 뒤 `./bin/bootstrap`을 재실행한다.
- Homebrew 오류: `/opt/homebrew/bin/brew doctor`를 실행한 뒤 다시 시도한다.
- mise 버전 조회/다운로드 오류: 네트워크를 확인한 뒤 `mise latest node`, `mise latest python`으로 원인을 보고 재실행한다.
- 기본 로그인 셸을 Homebrew zsh로 바꾸려면 `/etc/shells` 등록과 `chsh`가 필요하다. 스크립트는 인증을 요구하는 이 동작을 자동 실행하지 않으며, 완료 메시지의 명령을 검토한 후 직접 실행한다.

## 저장소에서 관리하지 않는 항목

- `~/.codex/config.toml`의 기본 모델, 추론 수준, 서비스 tier, 계획 모드와 하위 agent 기본값
- Codex 로그인, OAuth, API key, MCP 인증과 기기별 비밀값
- Codex의 프로젝트 신뢰 설정, 로컬 경로, 캐시·세션·로그와 기기별 role override
- 프로젝트별 언어 runtime 버전
- oh-my-zsh theme/plugin 선택, 기본 로그인 셸 변경
- Karabiner의 `automatic_backups`

이전 Codex 보조 명령과 저장소 구현은 더 이상 관리하지 않는다.

## Codex 공통 설정과 개인 설정

이 저장소는 공통 작업 방식과 검토 역할을 제공한다. 전역 지침 원본은 `agents/.agents/AGENTS.md`, 역할별 지침 원본은 `agent-roles/*.md`이다. `agent-roles/providers.toml`에서 설명과 프로바이더별 설정을 관리한다. 독립 검증에는 아래 검토 역할을 사용한다.

| 검토 역할 | 모델 | reasoning effort | 호출 기준 |
|---|---|---|---|
| `policy_reviewer` | `gpt-6.2-sol` | `high` | 정책·요구사항 적합성 |
| `test_reviewer` | `gpt-6.1-terra` | `high` | 테스트의 검증력과 누락 |
| `code_reviewer` | `gpt-6.1-terra` | `high` | 구조·컨벤션·유지보수성 |
| `reliability_reviewer` | `gpt-6.2-astra` | `high` | 동시성·데이터 변경·외부 연동 등 위험이 있는 작업 |

모델 선택은 [공식 모델 선택 가이드](https://developers.openai.com/api/docs/guides/model-selection)와 [하위 에이전트 설정 문서](https://learn.chatgpt.com/docs/agent-configuration/subagents)를 바탕으로 한 초기 운영 설정이다. 이 네 역할에 대한 직접 비교 실측 결과는 아니다. 검토자 파일에 `model`과 `model_reasoning_effort`를 함께 명시하여 부모 모델에 의존하지 않는다.

메인 에이전트가 조사·구현·검사 실행과 수정을 담당한다. 검토자는 같은 스냅샷과 승인된 요구사항을 독립적으로 검토하고 제품 코드를 수정하지 않는다. 공유 작업 트리에서 상태를 변경하는 검사는 순서를 조율한다. 메인은 중복 지적과 근거를 확인하고 수정한 뒤 해당 검토자를 재호출한다. 필수 수정 해결, 필요한 검사 통과, 요구사항 확인과 미검증 사항 공개 후 완료 후보를 보고한다. 두 차례 수정 후에도 남는 쟁점은 근거와 선택지를 사용자에게 보고하며 자동 통과시키지 않는다.

호출 예: “승인된 티켓과 연결 문서, 현재 diff를 기준으로 policy_reviewer, test_reviewer, code_reviewer를 호출하여 독립 검토해주세요. 데이터 정합성 위험이 있으므로 reliability_reviewer도 호출해주세요. 결과를 모두 수집하여 근거를 확인하고, 승인 범위의 문제를 수정한 뒤 해당 검토자에게 재검증을 요청해주세요.”

Codex 공통 역할은 `~/.codex/config.toml`의 `config_file`로만 등록한다. Codex가 `~/.codex/agents/`에서도 역할을 자동으로 읽으므로, 설치기는 이전에 만든 공통 역할 링크를 제거한다. 현재 세션에 새 역할이 보이지 않으면 새 세션에서 로딩과 선택 모델을 확인한다.

로컬 Codex CLI 0.167.2 검사에서는 심볼릭 링크를 `config_file`로 지정한 경우 실패했고, 링크가 가리키는 실제 TOML 경로를 명시하면 성공했다. bootstrap은 저장소의 실제 경로를 개인 `~/.codex/config.toml`의 관리 구간에 등록한다. 기존 등록이 같은 원본의 경로만 지정한 경우 설치기가 관리 구간으로 인계한다. 개인 옵션이나 다른 원본 경로가 있으면 해당 역할 이름을 표시하고 중단한다. 수동 설정 예시는 다음과 같다.

```toml
[agents.tuning_coordinator]
config_file = "../dotfiles/.codex/agents/tuning_coordinator.toml"
```

튜닝의 다른 역할과 기존 검토 역할도 각각 같은 방식으로 등록하고 새 실행에서 실제 생성과 응답을 확인한다. 설치기는 개인 `config.toml`의 역할 관리 구간을 갱신한다. 같은 이름의 수동 설정이 있으면 충돌을 보고한다. 설정 키와 상대 경로 규칙은 [공식 설정 참조](https://learn.chatgpt.com/docs/config-file/config-reference)를 따른다. 앱의 기존 대화에 변경된 설정이 즉시 반영되는지는 별도로 확인해야 한다.

메인 에이전트의 기본 model·effort는 각 머신의 `~/.codex/config.toml`에서 선택한다. 위 검토 역할은 각 파일의 명시적 설정을 사용한다. 계획 모드를 사용하지 않는 경우에는 plan mode 설정을 관리하거나 동기화할 필요가 없다.

새 공통 role 파일이 기존 `~/.codex/agents/*.toml`과 충돌하면 bootstrap은 중단한다. 기존 role의 model·effort와 개인 지침을 보존한 뒤, 공통 역할 지침을 병합하거나 백업한 다음 다시 실행한다. 개인 역할 파일은 `~/.codex/agents/`에서 별도로 관리한다.

## 개발 품질 튜닝

`quality-tune`은 검증된 개발 결과물을 전문가 토론과 전담 구현자 한 명으로 개선하는 명시적 호출 스킬이다. UI 표시 이름은 **개발 품질 튜닝**이다.

```text
$quality-tune 현재 검증을 통과한 변경사항을 튜닝해 주세요.
큰 작업 디렉터리는 development/수강신청이며, 도메인 책임과 유지보수성을 우선해 주세요.
```

위 상대 경로는 튜닝 대상 프로젝트 루트를 기준으로 한다. 기록은 `development/<task dir>/tune/<실행ID>/`의 `brief.md`, `decisions.md`, `handoff.md`에 남긴다. 큰 작업 디렉터리를 식별할 수 없으면 확인하며, 튜닝 때문에 별도 큰 작업 디렉터리를 만들지 않는다.

메인은 실행별 결과 요약을 `~/Documents/Codex/quality-tune-results/reports/<실행ID>.md`에 모은다. 책임 구조·성능·검증 및 모니터링의 전후 근거와 미확인 사항, 시작·종료 시각과 총 경과 시간을 기록한다. 변경 없이 종료하거나 중단해도 확인 가능한 내용을 남긴다. 공용 경로를 쓸 수 없으면 미저장과 이유를 보고한다.

| 역할 | 참여 | 모델 · 추론 수준 |
|---|---|---|
| `tuning_coordinator` | 독립 조정자 | `gpt-6.2-sol` · `high` |
| `tuning_fowler` | 공통: 변경 용이성 | `gpt-6.2-sol` · `medium` |
| `tuning_ousterhout` | 공통: 복잡도·추상화 | `gpt-6.2-sol` · `high` |
| `tuning_evans` | 공통: 업무 언어·책임 경계 | `gpt-6.2-sol` · `high` |
| `tuning_kleppmann` | 조건부: 데이터·부분 실패 | `gpt-6.2-sol` · `high` |
| `tuning_gregg` | 조건부: 성능·실측 | `gpt-6.2-sol` · `medium` |
| `tuning_implementer` | 단일 구현자 | `gpt-6.2-sol` · `medium` |

전문가들은 독립 연구 후 근거로 논박하며 대상 파일을 수정하지 않는다. 조정자가 결정을 취합하고 구현자 한 명이 수정한 뒤 관련 전문가가 의도 반영을 확인한다. 메인이 기존 검토자들을 호출해 최종 변경을 독립 검증한다. 메인도 튜닝 대상 코드는 수정하지 않는다. 쟁점별 최초 논박 1회와 새 근거가 있을 때의 보완·재논박 1회를 기본으로 하며, 현재 유지·보류를 허용한다. 실제 인물의 공개 원칙을 참고한 역할이며 모델 배정은 시범 운영으로 평가할 초기 설정이다.

스킬 원본은 `agents/.agents/skills/quality-tune/`, 설치 위치는 `~/.agents/skills/quality-tune/`다. `agents/openai.yaml`에서 표시 이름과 명시적 호출 정책을 설정한다. 튜닝 역할 원본은 `agent-roles/tuning_*.md`이며 Codex와 Claude용 등록 파일을 생성한다. 설치 후 새 역할이 현재 세션에 없으면 새 세션에서 호출한다. 에이전트 실행 한도는 개인 설정으로 관리한다.

상세 절차와 출처는 [스킬](agents/.agents/skills/quality-tune/SKILL.md)에서 연결한다. 기존 검토 역할과 개인 `config.toml`을 변경하지 않는다. 스킬 호출은 커밋·push·PR·외부 변경을 자동 승인하지 않는다.

역할이 목록에 표시돼도 런타임이 이름으로 생성을 거부하면 오류를 보고한다. 역할 파일의 지침·모델·추론 수준과 추가 필수 설정을 동등하게 적용할 수 있을 때만 역할별로 독립된 일반 하위 에이전트를 생성하며, 등록 이름 호출과 구분해 기록한다. 조건을 충족하지 못하면 진행을 중단한다.

