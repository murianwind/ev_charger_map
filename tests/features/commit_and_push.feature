# language: ko
기능: 워크플로 공용 커밋·푸시 스크립트
  워크플로가 바꾼 파일을 main에 올린다. 그 사이 다른 실행이 먼저 push했어도
  가능한 한 API를 다시 부르지 않고 rebase로 해결하고, 같은 파일이 충돌할
  때만 최신 main에서 명령을 다시 실행한다. 로컬 작업을 지울 수 있는 동작이라
  GitHub Actions 밖에서는 실행을 거부한다.

  배경:
    조건 원격 저장소에 data.txt와 other.txt가 있고 러너 작업 폴더가 그 복제본이다
    그리고 GitHub Actions 안에서 실행 중이다

  시나리오: 바뀐 파일이 없으면 커밋하지 않는다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 저장소의 커밋은 1개다

  시나리오: 바뀐 파일을 커밋해서 push한다
    조건 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 data.txt는 "runner"다
    그리고 다시 실행 명령은 실행되지 않았다

  시나리오: 그 사이 다른 파일이 push되었으면 rebase해서 push하고 다시 실행하지 않는다
    조건 다른 사람이 other.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 data.txt는 "runner"다
    그리고 원격 other.txt는 "rival"이다
    그리고 다시 실행 명령은 실행되지 않았다

  시나리오: 같은 파일이 충돌하면 최신 main에서 명령을 다시 실행해 push한다
    조건 다른 사람이 data.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "echo rerun >> data.txt; touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 data.txt는 "rival"과 "rerun" 두 줄이다
    그리고 다시 실행 명령은 실행되었다

  시나리오: 충돌이 아닌 이유로 pull이 실패하면 다시 실행하지 않고 push를 다시 시도한다
    조건 다른 사람이 other.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    그리고 러너의 첫 git pull이 충돌 없이 실패한다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 data.txt는 "runner"다
    그리고 원격 other.txt는 "rival"이다
    그리고 다시 실행 명령은 실행되지 않았다

  시나리오: pull이 계속 충돌 없이 실패하면 다시 실행하지 않고 실패로 끝난다
    조건 다른 사람이 other.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    그리고 러너의 git pull이 매번 충돌 없이 실패한다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 1로 끝난다
    그리고 원격 other.txt는 "rival"이다
    그리고 다시 실행 명령은 실행되지 않았다

  시나리오: 마지막 시도에서 충돌해도 다시 실행해 만든 커밋을 push한다
    조건 push 시도는 최대 1번까지 허용된다
    그리고 다른 사람이 data.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "echo rerun >> data.txt; touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 data.txt는 "rival"과 "rerun" 두 줄이다

  시나리오: 마지막 시도에서 충돌한 뒤 다시 실행한 명령이 실패해도 결과는 push하고 그 종료 코드로 끝난다
    조건 push 시도는 최대 1번까지 허용된다
    그리고 다른 사람이 data.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "echo rerun >> data.txt; exit 3"으로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 3으로 끝난다
    그리고 원격 data.txt는 "rival"과 "rerun" 두 줄이다

  시나리오: 마지막 시도에서 rebase가 성공해도 그 커밋을 push한다
    조건 push 시도는 최대 1번까지 허용된다
    그리고 다른 사람이 other.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 0으로 끝난다
    그리고 원격 data.txt는 "runner"다
    그리고 원격 other.txt는 "rival"이다
    그리고 다시 실행 명령은 실행되지 않았다

  시나리오 개요: push 시도 횟수가 양의 정수가 아니면 아무것도 하지 않고 거부한다
    조건 push 시도 횟수 환경변수가 "<값>"이다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 2로 끝난다
    그리고 원격 저장소의 커밋은 1개다

    예:
      | 값  |
      | 0   |
      | abc |
      | -1  |
      | 1.5 |

  시나리오: 재시도 대기 시간이 0 이상의 정수가 아니면 아무것도 하지 않고 거부한다
    조건 재시도 대기 시간 환경변수가 "abc"이다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 2로 끝난다
    그리고 원격 저장소의 커밋은 1개다

  시나리오: 다시 실행한 명령이 실패하면 결과는 push하되 그 종료 코드로 끝난다
    조건 다른 사람이 data.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "echo rerun >> data.txt; exit 3"으로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 3으로 끝난다
    그리고 원격 data.txt는 "rival"과 "rerun" 두 줄이다

  시나리오: GitHub Actions 밖에서는 작업 트리를 건드리지 않고 거부한다
    조건 GitHub Actions 밖에서 실행 중이다
    그리고 다른 사람이 data.txt를 "rival"로 고쳐 먼저 push했다
    그리고 러너가 data.txt를 "runner"로 고쳤다
    만일 다시 실행 명령 "touch rerun-marker"로 커밋·푸시 스크립트를 실행하면
    그러면 스크립트는 종료 코드 2로 끝난다
    그리고 러너 작업 폴더의 data.txt는 커밋하지 않은 "runner" 그대로다
    그리고 원격 data.txt는 "rival"이다
