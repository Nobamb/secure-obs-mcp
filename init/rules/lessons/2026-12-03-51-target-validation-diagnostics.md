# 대상 검증 오류에서 실패한 단계만 식별한다

- 2026-12-03 실사용 보고에서 OBS 장면 모음 불일치와 Windows 창 제목 불일치가 확인됐다. 두 검사는 기존 도구에서 같은 `TARGET_CHANGED`를 반환해 복구 순서를 알기 어려웠다. [상위 이슈](https://github.com/Nobamb/secure-obs-mcp/issues/50)
- 원인은 대상 검증 단계마다 서로 다른 조건을 확인하지만 응답에는 공통 결과 코드만 전달한 것이다.
- 기존 코드를 유지하면서 실패 지점에서 고정 `reason`과 로컬 복구 안내를 반환한다. 여러 검사가 실패하면 첫 이유를 반환하고, 사용자가 로컬에서 해결한 뒤 다시 확인한다. 진단과 감사에 실제 이름, 제목, 경로 및 OBS 원문을 넣지 않는다. [진단 계약](../../../docs/reference/error-codes.md#target-validation-details)
- 장면 모음과 창 불일치를 함께 주입한 모의 OBS 시험에서 순서와 녹화 시작 미전송을 확인했다. 기존 합성 Windows 창 시험에서 중복, 최소화, 이름 변경의 이유를 단언했다. 실제 Unity 복구는 별도 인수 시험으로 남아 있다. [자동 시험 결과](../../../docs/implementation/test-results.md) · [관련 이슈](https://github.com/Nobamb/secure-obs-mcp/issues/51)
