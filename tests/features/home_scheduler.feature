# language: ko
기능: 홈 스케줄러(도커) 스크립트의 비밀 처리와 실패 처리
  토큰과 웹훅 주소는 curl 명령행(ps에 보이는 곳)에 드러내지 않고
  표준입력으로만 넘긴다. API가 응답하지 않을 때 러너를 잘못 재시작하지
  않는다.

  시나리오: dispatch가 받아들여지면 성공으로 끝난다
    조건 curl이 dispatch를 받아들인다
    만일 워크플로 "update-status.yml"을 dispatch하면
    그러면 dispatch는 성공으로 끝난다
    그리고 토큰은 curl 명령행에 나타나지 않는다
    그리고 토큰은 curl이 표준입력으로 받은 설정에만 있다
    그리고 임시 폴더에 남은 파일이 없다

  시나리오: dispatch가 거부되면 응답 내용을 보여주고 실패한다
    조건 curl이 404와 "Not Found" 응답을 돌려준다
    만일 워크플로 "update-status.yml"을 dispatch하면
    그러면 dispatch는 실패로 끝난다
    그리고 출력에 "Not Found"가 있다
    그리고 임시 폴더에 남은 파일이 없다

  시나리오: 연결하지 못해도 실패 기록을 남기고 실패한다
    조건 curl이 연결하지 못한다
    만일 워크플로 "update-status.yml"을 dispatch하면
    그러면 dispatch는 실패로 끝난다
    그리고 출력에 "dispatch 실패"가 있다

  시나리오: inputs는 JSON 객체로 요청 본문에 들어간다
    조건 curl이 dispatch를 받아들인다
    만일 워크플로 "update-chargers.yml"을 inputs '{"retry_pending":"true"}'로 dispatch하면
    그러면 dispatch는 성공으로 끝난다
    그리고 요청 본문은 '{"ref":"main","inputs":{"retry_pending":"true"}}'이다

  시나리오 개요: JSON 객체가 아닌 inputs는 요청하지 않고 거부한다
    조건 curl이 dispatch를 받아들인다
    만일 워크플로 "update-chargers.yml"을 inputs '<inputs>'로 dispatch하면
    그러면 dispatch는 실패로 끝난다
    그리고 curl은 호출되지 않았다

    예:
      | inputs                       |
      | not-json                     |
      | [1, 2]                       |
      | {"a": 1}, "ref": "evil"      |

  시나리오: 워크플로 파일 이름이 이상하면 요청하지 않고 거부한다
    조건 curl이 dispatch를 받아들인다
    만일 워크플로 "../../evil.yml"을 dispatch하면
    그러면 dispatch는 실패로 끝난다
    그리고 curl은 호출되지 않았다

  시나리오: 러너 목록 대신 오류 응답을 받으면 재시작을 보류한다
    조건 curl이 러너 목록 대신 오류 응답을 돌려준다
    만일 러너 상태를 점검하면
    그러면 재시작은 보류된다

  시나리오 개요: 큰따옴표, 역슬래시, 줄바꿈이 든 헤더는 curl을 실행하지 않고 거부한다
    조건 curl이 정상 응답한다
    만일 secure_curl에 <문자>가 든 헤더를 넘기면
    그러면 secure_curl은 종료 코드 1로 끝난다
    그리고 curl은 호출되지 않았다

    예:
      | 문자     |
      | 큰따옴표 |
      | 역슬래시 |
      | 줄바꿈   |

  시나리오: 러너가 online이면 아무것도 하지 않는다
    조건 curl이 러너가 online이라고 응답한다
    만일 러너 상태를 점검하면
    그러면 재시작 신호는 보내지 않는다

  시나리오: 러너가 offline이면 알림을 보내고 재시작 신호를 보낸다
    조건 curl이 러너가 offline이라고 응답한다
    그리고 디스코드 웹훅 주소가 설정되어 있다
    만일 러너 상태를 점검하면
    그러면 재시작 신호가 전달된다
    그리고 디스코드 웹훅 주소는 curl 명령행에 나타나지 않는다
    그리고 디스코드 웹훅 주소는 curl이 표준입력으로 받은 설정에만 있다
    그리고 토큰은 curl 명령행에 나타나지 않는다
