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
4. **세션을 만든다.** 프로젝트 폴더에서 독립 세션으로 시작한다. `create_agent`는 비서의 하위 에이전트를 만들므로 쓰지 않는다.

   ```sh
   paseo run --no-wait --json --new-workspace local --cwd "<프로젝트 폴더>" --title "<카드 제목>" \
     --provider "<공급자/모델>" --thinking "<effort>" --mode "<claude는 bypassPermissions, codex는 auto-review>" "<지시>"
   ```

   지시에는 아래 내용만 담는다.

   ```text
   ~/.agents/skills/go/SKILL.md를 읽고 카드 <카드 ID>를 이 세션이 끝까지 수행하세요.
   시작 playbook: <이름>. 조사 결과가 다르면 이유를 남기고 바꾸세요.
   사용자 요청: <원문>
   허용 범위와 제약: <원문 또는 없음>
   작업 폴더: <project.work_paths>
   보드 기록은 ~/.agents/skills/go/references/board.md를 따르세요. 비서가 곧 이 세션을 카드에 연결합니다.
   ```

5. **연결한다.** 반환된 `agentId`와 `paseo daemon status --json`의 `serverId`로 주소를 만들어 `workboard task attach CARD paseo://h/<serverId>/agent/<agentId>`를 실행한다. `task show`의 `flow.session`을 확인한다. 연결에 실패하면 세션을 새로 만들지 말고 원인을 해결한다.
6. **알린다.** 카드, playbook, 세션, 다음에 사용자가 할 일을 짧게 알리고 응답을 끝낸다.

생성 요청의 응답이 끊기면 `paseo ls --json`에서 같은 제목의 세션을 먼저 찾는다. 같은 카드로 세션을 두 개 만들지 않는다.

## 세션 교체

이전 세션이 실행 중이면 `paseo stop`으로 멈추고 상태를 확인한다. 4번과 같은 방법으로 새 세션을 만들되, 지시에 이전 세션 주소와 작업 기록 위치를 넣고 "카드의 리포트와 결정, 작업 기록을 먼저 읽고 마지막으로 끝난 단계부터 이어가세요"를 추가한다. `workboard task handoff CARD <이전 주소> <새 주소>`로 연결한다.
