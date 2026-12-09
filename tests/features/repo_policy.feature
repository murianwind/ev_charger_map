# language: ko
기능: 저장소 구성 규칙
  배포물이 조용히 바뀌거나 빠지지 않도록 구성 파일의 약속을 고정한다.

  시나리오: 러너 이미지는 버전 태그와 digest로 고정한다
    만일 combined-stack/Dockerfile의 베이스 이미지를 읽으면
    그러면 베이스 이미지에는 latest 태그가 없다
    그리고 베이스 이미지는 버전 태그와 sha256 digest로 고정되어 있다

  시나리오: 베이스 이미지는 Dependabot이 정기적으로 갱신 PR을 올린다
    만일 .github/dependabot.yml을 읽으면
    그러면 docker 생태계의 /combined-stack 디렉터리가 매주 갱신 대상이다

  시나리오: Dockerfile이 복사하는 파일은 모두 저장소에 있다
    만일 Dockerfile의 COPY 목록을 읽으면
    그러면 복사 원본은 모두 combined-stack 안에 있다

  시나리오: 스크립트가 source하는 파일도 이미지에 복사된다
    만일 combined-stack 스크립트들이 source하는 파일을 모으면
    그러면 그 파일은 모두 Dockerfile에서 복사된다

  시나리오: combined-stack의 스크립트는 모두 이미지에 복사된다
    만일 combined-stack의 셸 스크립트를 모으면
    그러면 그 스크립트는 모두 Dockerfile에서 복사되고 실행 권한이 주어진다

  시나리오: 쿨다운 기록을 쓰는 두 워크플로는 기록을 러너 볼륨 안에 둔다
    만일 update-chargers.yml과 update-status.yml을 읽으면
    그러면 둘 다 쿨다운 기록 경로를 작업 공간의 부모 폴더로 지정한다
