# Unity 녹화에서 TARGET_CHANGED가 반복되고 원인을 알 수 없다

- 발생 날짜: 2026-12-15
- 관련 이슈 및 PR: 상위 [#50](https://github.com/Nobamb/secure-obs-mcp/issues/50), [#51](https://github.com/Nobamb/secure-obs-mcp/issues/51) 후속. 새 이슈는 아직 만들지 않았다.
- 관련 모듈: `src/secure_obs_mcp/targets.py`(`inspect_window`, `Targets.verify`), `application.py`(`status`), `errors.py`
- 분류 및 검색 태그: obs, target-changed, window-title, unity, diagnostics, usability
- 사용 사례: Unity 가이드 영상 녹화. Unity Game 탭을 독립 창으로 떼고 `obs_status`를 확인했다.

## 발생한 문제

1. Game 탭을 독립 창으로 분리하자 `obs_status`가 `policy_ready:false`, `setup_code:TARGET_CHANGED`로 바뀌었다.
2. Unity 창 제목을 코드로 등록값과 비슷하게 고정해도 같은 결과였다.
3. `obs_select_target`도 `{"ok":false,"code":"TARGET_CHANGED"}`만 돌려줬다. 어떤 검사가 실패했는지 알 수 없어서 사용자와 에이전트가 후보를 하나씩 추측해야 했다.
4. 녹화 한 번을 하려고 Unity 창 모양, 창 제목, OBS 소스, 장면 모음을 모두 사람이 맞춰야 했다.

## 근본 원인

**확인된 사실 (소스 기준)**
- `inspect_window`는 등록한 창을 `제목 + 클래스 + 실행 파일 경로`로 찾는다. 제목은 글자까지 같아야 하고(대소문자만 무시), 같은 제목의 창이 둘 이상이어도 실패한다.
- `Targets.verify`는 OBS 소스의 `window` 설정이 같은 키(`제목:클래스:실행파일`)와 일치하는지도 본다. 제목이 바뀌면 OBS 소스 설정도 같이 달라져야 한다.
- Unity 에디터 창 제목은 `프로젝트 - 씬 이름 - 플랫폼 - 버전 <그래픽 API>` 형식이다. 씬을 바꾸거나 Play를 시작하면 바뀌고, 그래픽 API 꼬리표는 Unity가 자동으로 붙여서 코드로 뺄 수 없다.
- `Application.status()`는 `with suppress(ObsError)` 안에서 검증하고, 실패하면 `setup_code = error.code`만 남긴다. `ObsError.reason`(`SOURCE_WINDOW_MISMATCH`, `WINDOW_TITLE_NOT_FOUND` 등)은 버려진다.
- 이번 환경에서는 `obs_select_target`의 오류 응답에도 `reason`과 `message`가 없었다. 설치된 서버가 `errors.py`의 진단 계약과 다르게 동작하는지는 확인하지 못했다.

**추측 (검증하지 못함)**
- 이번 실패의 실제 검사 단계. 후보는 `SOURCE_WINDOW_MISMATCH`, `WINDOW_TITLE_NOT_FOUND`, `WINDOW_AMBIGUOUS`, `SOURCE_MISMATCH`이다. 이유 코드를 받지 못해 하나로 좁히지 못했다.
- Game 창을 독립 창으로 떼면 같은 Unity 프로세스에 창이 둘이 되어, 등록 당시 창과 다른 창이 대상이 되었을 가능성.

## 해결 방법

이번 작업에서는 해결하지 못했다. 에이전트는 OBS 설정, 정책 파일, MCP 소스를 바꾸지 않고, `policy_ready` 값을 직접 바꾸지도 않았다. Unity 창 제목 고정은 사용자가 녹화 한정으로 허락한 방법만 썼다. 결과는 여전히 `TARGET_CHANGED`였고 사용자가 OBS 쪽을 확인하는 것으로 넘겼다.

## 재발 방지 규칙

현재 규칙(운영):
- `TARGET_CHANGED`가 나오면 `reason`이 있는지 먼저 본다. 없으면 장면 모음 → 캡처 소스의 대상 창 → 소스 개수 → Unity 창 제목 순으로 사용자가 로컬에서 확인한다.
- 에이전트는 상태 값을 바꾸거나 정책을 우회하지 않는다. 막히면 사용자에게 어떤 항목을 보라고 구체적으로 알린다.

개선 제안 (보안 정책을 바꾸는 항목은 관리자 검토 후에만 반영한다. 이 문서가 정책을 완화하는 근거가 되지 않는다):
1. **이유 코드 전달**: `obs_status`와 `obs_select_target`이 실패 시 `reason`과 고정 `message`를 돌려준다. 실제 창 제목과 OBS 이름은 넣지 않는다. 지금도 진단 표(`TARGET_DIAGNOSTICS`)가 있으므로 `status`가 `error.code` 대신 `error.result()`의 `reason`을 `setup_reason`으로 같이 내보내면 된다. 보안 완화가 없는 개선이다.
2. **여러 단계 실패 목록**: 첫 실패만 알리지 말고 `setup_checks: [{check, ok}]`처럼 단계별 통과 여부를 알려 준다. 고정 이름만 쓰므로 정보 노출은 늘지 않는다.
3. **로컬 재등록 한 줄 명령**: 제목이 바뀌었을 때 사용자가 로컬에서 같은 창을 한 번의 승인으로 다시 등록하는 절차를 문서에 명시한다. 등록은 계속 사용자 로컬 작업이다.
4. **제목 비교 방식 검토 (관리자 승인 필요)**: 에디터처럼 제목이 자주 바뀌는 창을 위해, 제목 전체 일치 대신 `실행 파일 경로 + 창 클래스 + 제목 접두어`로 식별하는 옵션을 검토한다. 완화되는 부분(다른 창이 같은 접두어를 쓸 가능성)을 위협 모델에 적고, 창이 하나뿐일 때만 통과시키는 조건을 유지한다.
5. **더 안정적인 대상 문서화**: Unity는 에디터 대신 개발 빌드(Player) 창을 쓰면 제목이 고정이고 에디터 UI가 없다. 사용 가이드에 이 선택지를 권장 순서로 적는다.

## 검증 방법 및 결과

- 소스에서 `targets.py`, `errors.py`, `application.py`를 읽어 위 "확인된 사실"을 대조했다.
- `obs_status` 2회, `obs_select_target` 1회 호출 결과가 모두 `TARGET_CHANGED`였고 이유 코드는 없었다.
- 개선 제안은 구현·시험하지 않았다. 구현하면 이유 코드가 응답에 들어가는지, 제목·이름이 응답과 로그에 없는지 회귀 시험이 필요하다.

## 적용 범위 및 한계

- 이 기록은 한 번의 실사용(Unity 에디터, Windows)에서 나온 것이다. 실패한 검사 단계는 확인하지 못했다.
- 설치된 서버와 저장소 소스의 버전 차이는 확인하지 않았다.
- 제안 4는 보안 경계에 영향이 있으므로 이 문서만으로 반영하지 않는다.
- 관련: [대상 검증 오류에서 실패한 단계만 식별한다](2026-12-03-51-target-validation-diagnostics.md), `docs/TROUBLESHOOTING.md`.

## 2026-12-15 후속 수정

- 저장소 소스와 회귀 테스트에서 `obs_status`가 준비 검사 오류를 버리던 경로를 확인했다. 위 실사용 기록의 `setup_code`는 당시 관찰값이고, 수정 전 저장소의 상태 응답은 이 필드를 반환하지 않았다. Windows 검사는 후보를 셀 때 대소문자를 무시하고, 최종 제목은 정확히 비교한다.
- 준비 검사 실패는 `setup_code`, 등록된 상세 진단은 `setup_reason`과 `setup_message`로 전달한다. 도구 실행에서는 `reason`과 `message`를 사용한다. 첫 실패를 로컬에서 해결한 뒤 다시 확인한다. 공개 진단에는 실제 제목과 OBS 설정값을 넣지 않는다.
- OBS 미리보기에서 의도한 창을 직접 선택한 후, `rebind-window`로 기존 대상 ID를 유지하면서 정확한 제목과 선택자만 새 정책 파일에 저장한다. 같은 창 클래스와 실행 파일 경로를 확인하고 로컬 확인을 받는다. [제목 갱신 절차](../../../docs/implementation/local-setup.md#refresh-an-enrolled-window-title)
- 설치 휠 테스트 54개가 통과했다. 당시 Unity 세션에서 처음 실패한 검사는 확인되지 않았고, 실제 OBS에서의 Unity 복구는 별도 확인이 필요하다. [자동 검증 결과](../../../docs/implementation/test-results.md)

## 요청 시점 창 선택으로 변경

- 새 빌드의 실제 OBS 읽기 전용 점검에서 기존 등록 정보와 현재 선택값을 비교했다. 제목만 달랐고, 현재 선택된 창의 클래스와 실행 파일 경로를 Windows에서 확인했다.
- 사용자가 승인한 후속 설계는 실행 시 OBS의 현재 선택값을 검증한다. 등록된 클래스와 실행 파일 경로를 확인하고, 승인 시점의 선택값과 Windows 창 및 프로세스 식별값을 후속 검사와 대조한다. 같은 대상 ID로 진행 중인 녹화에서도 승인한 창을 계속 확인한다. [사용 절차](../../../docs/implementation/local-setup.md#use-the-window-currently-selected-in-obs) · [검증 결과](../../../docs/implementation/test-results.md)
- 후속 휠을 기존 정책으로 실행한 실제 OBS 읽기 전용 검사에서 `policy_ready: true`를 확인했다. 실제 녹화와 재생은 후속 검증 대상이다.

## 2026-12-15 추가 사례: 같은 증상이 에이전트 세션에서 재현 (변경 근거)

후속 수정 이후에도 Unity 가이드 영상 녹화에 사용한 에이전트 세션에서 같은 증상이 다시 나타났다.

**관찰한 사실 (에이전트 세션, 이름·경로 없이)**
- `obs_status`: `connected:true`, `policy_ready:false`, `setup_code:TARGET_CHANGED`. 응답에 `setup_reason`·`setup_message`가 **없었다**. 위 후속 수정(진단 필드)이 이 클라이언트가 실행하는 서버에는 반영돼 있지 않다는 뜻이다. 설치본이 옛 버전일 가능성이 크지만 버전은 확인하지 못했다(**미검증**).
- OBS 프로필·장면 모음은 정책이 요구하는 값과 같았고(창 제목 표시줄로 확인), `obs_list_targets`에도 대상이 정상으로 나왔다. 남은 후보는 창 제목, 캡처 소스의 대상 창, 소스 개수다.
- Unity 에디터 창 제목은 `... <DX12>`처럼 그래픽 API 꼬리표가 붙는다. 사용자 허락을 받고 `EditorApplication.updateMainWindowTitle`로 제목을 등록값 형태로 고정해 봤지만, 꼬리표는 Unity가 그 뒤에 다시 붙여서 지워지지 않았다. 제목 고정은 이 환경에서 쓸 수 없는 우회다.
- 에이전트는 OBS 설정, 정책 파일, MCP 소스를 바꾸지 않았고 `policy_ready`를 우회하지 않았다. 녹화는 시작하지 못했다.

**사용자 불편 (고칠 지점)**
- 사용자가 "OBS 소스를 `<DX12>` 창으로 바꾸고 Game 창도 거기로 옮기라는 뜻이냐"고 되물을 만큼, 어느 검사가 실패했는지 에이전트도 사용자도 알 수 없었다. 이유 코드가 응답에 없으면 원인 추측과 사람 손 조정이 반복된다.
- 정확한 제목 일치와 승인 시점 창 검증이 에디터 창에는 지나치게 깨지기 쉽다. 꼬리표나 씬 이름이 바뀔 때마다 재등록이 필요하다.

**다음에 할 일 (보안 정책을 완화하지 않는 범위)**
1. 클라이언트가 실행하는 서버가 이 저장소의 최신 휠인지 확인하고, 아니면 다시 설치한다. 재설치 뒤 `obs_status`가 `setup_reason`을 돌려주는지 본다.
2. 위 후속 수정의 `rebind-window` 또는 요청 시점 창 선택 절차로 현재 Unity 창을 다시 등록한다(사용자 로컬 작업, 로컬 확인 필요).
3. 그래도 막히면 `setup_reason`으로 실패 단계를 정하고 그 단계만 고친다. 에디터 대신 개발 빌드(Player) 창을 쓰면 제목이 고정이라 등록이 안정적이다(기존 제안 5).
4. 정책 완화(제목 접두어 식별 등)는 기존대로 관리자 검토 후에만 한다. 이 기록은 완화의 근거가 아니다.

**검증 상태**: 위는 `obs_status`·`obs_list_targets` 호출과 창 제목 확인에서 얻은 관찰이다. 실패한 검사 단계, 설치본 버전, 재설치 후 복구 여부는 모두 **미검증**이다.

## 등록 설치본 비교와 복구

- 위 추가 사례를 확인하기 위해 Codex와 Claude에 등록된 인터프리터를 각각 새 stdio 프로세스로 실행했다. 두 설치본 모두 `0.1.0a1`이었고 준비 검사에 실패했다. Claude 등록본은 추가 사례와 같은 `TARGET_CHANGED`를 반환했다. 설치된 코드가 기존 정책의 제목을 OBS 선택값 및 실제 Windows 창과 비교하는 것을 확인했다.
- 현재 OBS에서 선택한 Unity 창의 제목은 정책에 저장된 제목과 달랐다. 두 전용 환경을 `0.1.0a1+1`로 업데이트하자 같은 OBS 소스와 기존 정책으로 연 새 연결에서 모두 `server_version: 0.1.0a1+1`, `policy_ready: true`를 반환했다. 이미 열려 있던 MCP 연결은 이전 빌드를 계속 실행하므로 업데이트 후 새 연결에서 확인한다.
- 모의 OBS에서 `<DX12>`가 붙은 현재 선택값으로 기존 정책의 녹화 요청을 검증했고, 승인 도중 다른 창을 선택하면 `StartRecord`가 전송되지 않는 것을 확인했다. 이번 실제 Unity 검증은 읽기 전용 준비 검사까지 진행했다. [검증 결과](../../../docs/implementation/test-results.md)
