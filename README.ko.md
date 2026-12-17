# Secure OBS MCP

[English](README.md)

Secure OBS MCP는 로컬 Codex 또는 Claude Code 세션에서 승인된 프로그램 창을 OBS Studio로 캡처하기 위한 Windows 우선 프로젝트입니다. Unity UI 변경을 캡처하거나 짧은 게임 플레이 테스트를 녹화하는 데 사용할 계획입니다.

**상태:** 설치된 wheel을 대상으로 단위·모의 OBS 시험을 실행하는 로컬 구현 후보 `0.1.0a1`입니다. 공개 릴리스와 실기 검증된 OBS·클라이언트 조합은 아직 없습니다. [구현 진행 상태와 남은 검증](docs/implementation/README.md)

## 동작 구조

로컬 MCP 클라이언트 → stdio → 정책 검사와 로컬 승인 → 127.0.0.1:4455의 인증된 OBS WebSocket → 로컬 캡처 폴더

OBS 상태 조회, 사전 승인 대상 목록 조회 및 선택, PNG 저장, 소유 녹화 시작·일시정지·재개·정지·결과 조회를 구현했습니다. 캡처 응답에는 파일 메타데이터가 포함됩니다. 방송, 카메라·마이크 활성화, 전체 화면 캡처, 원격 OBS 연결, 임의 OBS 명령, 파일 업로드는 초기 범위에서 제외합니다. 현재 후보는 OBS 33.0.3의 창 캡처와 Python 3.14를 대상으로 하며 실기 인수 검증은 남아 있습니다.

## 시작하기

1. [호환성 표](docs/COMPATIBILITY.md)에서 빌드와 함께 검증된 Windows, OBS, Python, 로컬 클라이언트 버전을 확인합니다.
2. 검증된 빌드가 나오면 [설치 가이드](docs/installation/README.md)에 따라 격리된 Python 환경과 인증된 OBS WebSocket, 무음 캡처 전용 프로필을 설정합니다.
3. 캡처 대상 창을 한 번 등록한 뒤, 사용할 로컬 MCP 클라이언트마다 빌드를 한 번씩 등록합니다. 새 클라이언트 세션을 열고 `obs_status`로 상태를 확인해 달라고 요청합니다. [클라이언트 등록](docs/installation/mcp-clients.md)

로컬 개발에는 [해시 검증 설치와 시험 명령](docs/implementation/development.md)을 사용합니다. 실제 촬영과 클라이언트 등록은 별도 승인한 [인수 시험](tests/manual/windows-acceptance.md)에서 진행합니다.

평소에는 OBS와 등록된 창을 열어 둔 상태에서 에이전트에 캡처를 요청합니다. Windows 승인창이 뜨면 확인 후 승인합니다.

> 승인된 Unity Game 창을 5초간 녹화하고 저장된 파일의 상대 경로를 알려 줘.

MCP 정책은 이 서버를 통과하는 요청에 적용됩니다. 동일한 Windows 계정으로 실행되는 다른 도구는 OBS와 저장 파일에 별도로 접근할 수 있습니다. OBS 네트워크 노출 범위는 방화벽과 라우터 설정에 따라 달라집니다. [위협 모델](docs/security/THREAT_MODEL.md) · [개인정보 및 로컬 데이터](docs/PRIVACY.md)

## 창 캡처 문제 해결

1. **OBS 창 목록에 대상이 없습니다.** OBS와 같은 Windows 데스크톱에서 대상 창을 열고, 최소화돼 있으면 복원합니다. **윈도우 캡처 → 속성**을 다시 열어 **윈도우** 목록을 확인합니다. Unity의 Game 뷰가 에디터 안에 탭으로 붙어 있다면, Game 탭을 에디터 밖으로 끌어 독립 창으로 띄우면 해당 뷰만 캡처할 수 있습니다. [Unity 창 배치 가이드](https://docs.unity3d.com/6000.5/Documentation/Manual/CustomizingYourWorkspace.html)
2. **미리보기가 검게 나옵니다.** **윈도우 캡처 → 속성 → 윈도우**에서 선택한 창의 전체 제목을 확인합니다. Unity 에디터의 메인 창은 씬이 바뀌면 제목도 바뀔 수 있습니다. 제목이 정확히 일치해야 하는 설정에서는 OBS가 이전 제목을 계속 찾으므로 현재 창을 다시 선택합니다. **자동**에서도 미리보기가 검으면 **신식(WGC)**으로 바꿔 봅니다. OBS 33.0.3에서 DX12로 실행 중인 Unity 에디터의 미리보기가 이 방법으로 표시되는 것을 확인했습니다. 캡처를 요청하기 전에 OBS 미리보기에 원하는 화면이 나오는지 확인합니다. [OBS 창 캡처 문서](https://obsproject.com/kb/window-capture-sources)
3. **OBS 미리보기는 정상인데 MCP가 `TARGET_CHANGED`를 반환합니다.** `obs_status`의 실패 이유를 확인합니다. 이 서버가 한 창을 확인한 뒤 그 창의 제목만 바뀌면 준비 상태는 유지되고, 진행 중인 녹화는 그 이유로 멈추지 않습니다. 새 캡처와 녹화는 매번 로컬 승인이 필요하며 승인 창에는 현재 제목이 표시됩니다. 이 서버 프로세스가 그 창을 아직 확인하지 않았거나, 창을 닫았다 다시 열었거나, 프로세스가 바뀌었다면 기존 소스에서 현재 창을 선택하고 미리보기를 확인합니다. OBS의 정확한 제목 일치 설정을 사용합니다. 창 클래스, 실행 파일, 또는 다른 소스 설정이 바뀌면 로컬에서 다시 등록합니다. [오류 코드](docs/reference/error-codes.md) · [로컬 대상 등록](docs/implementation/local-setup.md)
4. **`obs_list_targets`가 빈 목록을 반환합니다.** 현재 MCP 클라이언트가 등록된 대상이 들어 있는 정책 파일을 읽는지 확인합니다. 정책 파일이나 설정에 지정한 경로를 바꿨다면 해당 클라이언트를 다시 시작하고 목록을 조회합니다. [클라이언트 설정](docs/installation/mcp-clients.md)
5. **도구가 `BUSY`를 반환합니다.** 다른 MCP 클라이언트가 도구를 실행하거나 녹화 결과를 저장하는 중일 수 있습니다. 작업이 끝나면 같은 연결에서 다시 요청합니다. 이전 빌드에서 업데이트했다면 각 클라이언트를 한 번씩 다시 시작해 새 MCP 서버를 실행합니다. [`BUSY` 문제 해결](docs/TROUBLESHOOTING.md)

## 프로젝트 문서

- [전체 문서](docs/README.md)와 [API 레퍼런스](docs/reference/API.md)
- [개발 명세](init/development-spec/README.md)와 [기여 가이드](CONTRIBUTING.md)
- [MIT 라이선스](LICENSE)와 [외부 의존성 고지](THIRD_PARTY_NOTICES.md)
- [보안 정책과 취약점 제보](SECURITY.md)
