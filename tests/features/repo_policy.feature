# language: ko
기능: 저장소 구성 규칙
  배포물이 조용히 바뀌거나 빠지지 않도록 구성 파일의 약속을 고정한다.
  집 러너 스택(Dockerfile, cron, 상태 점검)은 별도 저장소 home-runners에서 관리한다.

  시나리오: 쿨다운 기록을 쓰는 두 워크플로는 기록을 러너 볼륨 안에 둔다
    만일 update-chargers.yml과 update-status.yml을 읽으면
    그러면 둘 다 쿨다운 기록 경로를 작업 공간의 부모 폴더로 지정한다
