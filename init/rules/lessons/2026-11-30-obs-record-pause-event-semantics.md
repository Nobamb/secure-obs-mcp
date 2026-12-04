# OBS 일시정지는 이벤트와 상태 조회를 함께 확인한다

- 발생 날짜는 2026-11-30입니다. 관련 모듈은 녹화 세션과 OBS WebSocket 통합 테스트입니다.
- OBS WebSocket 5.7.6은 `RecordStateChanged`의 `PAUSED` 이벤트에서 `outputActive=false`를 보냅니다. 별도의 `GetRecordStatus`는 출력이 살아 있는지와 일시정지 여부를 각각 반환합니다. 기존 모의 이벤트는 상태 조회의 활성 플래그를 복사했고, 코드도 `PAUSED` 이벤트를 활성으로만 인정했습니다. [OBS 이벤트 구현](https://github.com/obsproject/obs-websocket/blob/5.7.6/src/eventhandler/EventHandler_Outputs.cpp#L19) · [OBS 상태 조회 및 일시정지 구현](https://github.com/obsproject/obs-websocket/blob/5.7.6/src/requesthandler/RequestHandler_Record.cpp#L34)
- 일시정지·재개 명령은 해당 이벤트를 제한 시간 내에 받은 뒤 실제 상태를 확인하도록 수정했습니다. 기존 녹화의 종료 기한은 유지합니다.
- 재발 방지를 위해 모의 피어는 이벤트의 전환별 활성 플래그를 구현합니다. 명령 응답이 일시정지 이벤트보다 앞서는 T11 회귀 시험도 실행합니다.
- 같은 T11 시험은 수정 전 wheel에서 `UNKNOWN`으로 실패했고 수정한 wheel에서는 통과했습니다. 이 근거는 모의 OBS 통합 시험입니다.
- 전용 프로필에서 OBS가 스트림 인코더를 녹화와 공유할 때 일시정지 요청 이후 녹화가 계속됐습니다. 해당 시험에서는 OBS 제어 화면에서 출력 정지를 확인했습니다. 이벤트 대기 시간이 끝나도 상태 조회로 활성 출력과 변하지 않은 일시정지 상태를 확인할 수 있으면 `UNSUPPORTED_RPC`를 반환하고 기존 녹화 감시를 유지하도록 보완했습니다. 모의 회귀 시험에서 기한에 정지 RPC가 한 번만 전송됐습니다.
