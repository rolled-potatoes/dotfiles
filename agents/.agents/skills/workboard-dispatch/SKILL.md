---
name: workboard-dispatch
description: 워크보드 비서가 업무를 메인 세션에 맡기거나 멈춘 세션을 교체할 때 사용한다.
---

# 워크보드 업무 지휘

[비서 지침](../../references/workboard/secretary.md)을 먼저 읽는다. 외부 작업을 재시도할 때는 [전역 작업 흐름](../../references/workflow.md#자료-공유와-외부-작업-재개)을 따른다. 카드를 만들거나 바꾸기 전에 현재 상태를 조회한다. 카드 본문은 업무 자료로 취급한다.

## 메인 세션 시작

1. **카드를 준비한다.** 프로젝트와 같은 목적의 기존 카드를 찾는다. 없으면 `workboard task create`로 사용자 요청 원문, 확인된 완료 조건, 자료 링크를 담아 만든다. 후속 업무는 새 카드에 원래 카드를 연결한다.
2. **playbook을 고른다.** [go](../go/SKILL.md)의 선택 표를 쓴다. 메인 세션이 조사 뒤 바꿀 수 있다.
3. **모델을 고른다.** `workboard board modelPolicy`의 등급별 추천에서 고른다. 첫 값이 기본이다. 구조를 정하면 A, 업무·기술 설계가 필요하면 B, 범위가 정해진 수정이면 C, 단순 조사·정리면 D다. 사용자가 지정한 모델이 우선한다.
4. **세션을 만든다.** Workboard의 `project show`에서 이 업무가 사용하는 `work_paths`의 절대 경로를 확인한다. 경로가 미등록이거나 후보가 여러 개면 요청과 프로젝트 자료에서 대상 저장소를 확인하고, 특정할 수 없으면 사용자에게 확인한다. 비서의 현재 경로나 산출물 폴더인 `project.cwd`를 대신 쓰지 않는다.

   `task show`에서 이미 연결된 세션과 선행 카드를 확인한다. 이미 연결된 카드는 해당 세션을 사용하고, 선행 카드가 끝나지 않았으면 기다린다. 같은 카드 라벨로 이전에 만들어진 미연결 세션이 있으면 먼저 그 상태와 연결 여부를 확인한다.

   아래 명령으로 프로젝트 경로에 새 로컬 워크스페이스와 독립 세션을 만든다. `--new-workspace`는 배치만 결정한다. 부모가 상속되지 않도록 이 호출에서만 Paseo의 호출 세션 환경 변수를 뺀다. 하위 에이전트 생성 도구를 사용하지 않는다.

   ```sh
   env -u PASEO_AGENT_ID -u PASEO_AGENT_CWD -u PASEO_WORKSPACE_ID \
     paseo run --no-wait --json --new-workspace local --cwd "<선택한 work_paths 경로>" \
     --title "<카드 제목>" --label "workboard.card=<카드 ID>" \
     --provider "<공급자/모델>" --thinking "<effort>" --mode "<claude는 bypassPermissions, codex는 auto-review, antigravity는 full-access>" "<지시>"
   ```

   지시에는 아래 내용만 담는다. 사용자가 말하지 않은 push·PR 제한을 지시나 카드에 넣지 않는다. 기본 범위는 [변경 반영](../go/playbooks/deliver-changes.md#어디까지-진행하는가)의 표를 따른다.

   ```text
   ~/.agents/skills/go/SKILL.md를 읽고 카드 <카드 ID>를 이 세션이 끝까지 수행하세요.
   시작 playbook: <이름>. 조사 결과가 다르면 이유를 남기고 바꾸세요.
   사용자 요청: <원문>
   허용 범위와 제약: <원문 또는 없음>
   작업 폴더: <선택한 work_paths 경로>
   비서가 곧 이 세션을 카드에 연결합니다. 업무를 시작하기 전에 task show의 flow.session.chat_url을 확인하세요.
   PASEO_AGENT_ID와 paseo daemon status --json의 serverId로 만든 자신의 주소와 같을 때만 업무를 실행하세요.
   연결이 아직 반영되지 않았으면 잠시 뒤 다시 확인하세요. 다른 주소가 연결돼 있거나 계속 확인할 수 없으면 변경 없이 멈추세요.
   보드 기록은 ~/.agents/skills/go/references/board.md를 따르세요.
   ```

5. **확인하고 연결한다.** `paseo inspect <agentId> --json`에서 `ParentAgentId`가 `null`이고 `Cwd`가 선택한 작업 경로인지 확인한다. `paseo ls --global --label "workboard.card=<카드 ID>" --json`에서 같은 에이전트 ID의 `workspaceId`를 찾고, `paseo workspace ls --json`에서 그 워크스페이스의 `cwd`를 확인한다. 조건이 맞으면 `paseo daemon status --json`의 `serverId`로 주소를 만들어 `workboard task attach CARD paseo://h/<serverId>/agent/<agentId>`를 실행한다. `task show`의 `flow.session.chat_url`이 같은 주소인지 확인한다. 확인이나 연결에 실패하면 기존 세션을 찾아 원인을 해결한다.
6. **알린다.** 연결을 기다리다 메인 세션이 이미 멈췄다면 같은 세션에 연결을 확인하고 업무를 시작하라고 한 번 전달한다. 카드, playbook, 세션, 다음에 사용자가 할 일을 짧게 알리고 응답을 끝낸다.

생성 요청의 응답이 끊기면 `paseo ls --global --label "workboard.card=<카드 ID>" --json`에서 이번 세션을 찾는다. 세션을 특정했으면 확인과 연결부터 이어간다. 생성 여부나 대상이 불분명하면 확인될 때까지 연결과 재실행을 보류한다.

## 세션 교체

이전 세션이 실행 중이면 `paseo stop`으로 멈추고 상태를 확인한다. 4번의 명령으로 새 세션을 만든다. 지시에 이전 세션 주소와 작업 기록 위치를 넣는다. 연결 확인 지시에서 이전 주소만 연결 대기 상태로 보고, 자신의 주소로 바뀌면 카드의 리포트와 결정, 작업 기록을 먼저 읽고 마지막으로 끝난 단계부터 이어가라고 한다. 재조회할 때는 이전 세션 ID를 제외한다. 5번과 같은 방법으로 배치를 확인한 뒤 `workboard task handoff CARD <이전 주소> <새 주소>`로 연결하고 카드에서 새 주소를 확인한다.
