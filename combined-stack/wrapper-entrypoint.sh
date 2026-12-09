#!/bin/bash
set -e

# 원본 이미지의 entrypoint.sh는 러너 설치 폴더(WORKDIR)에서 ./config.sh처럼
# 상대경로로 실행되게 되어 있다. 지금 있는 위치(=컨테이너 시작 시 WORKDIR)를
# 기억해뒀다가, cron을 띄운 뒤 다시 그 자리로 돌아가서 원본 entrypoint를 이어받는다.
RUNNER_HOME="$(pwd)"

# cron이 쓸 환경변수 파일을 만든다(필수 변수 검사 포함, 비밀이 든 파일이라 권한은 600).
/repo_scripts/write_cron_env.sh /etc/environment

echo "[scheduler] cron 시작 (10분마다 상태 갱신 워크플로 dispatch, 매일 04:00 KST 지역 갱신 워크플로 dispatch + 04:35~09:35 매시 35분에 직전 지역 갱신이 실패했으면 재시도, 5분마다 러너 헬스체크)"
cron

echo "[runner] GitHub Actions 러너 시작"
cd "$RUNNER_HOME"
# derskythe/github-runner 베이스는 entrypoint.sh를 절대경로(/entrypoint.sh)가
# 아니라 WorkingDir(/actions-runner) 기준 상대경로로 둔다 — myoung34에서
# 옮기면서 여기만 절대경로 -> 상대경로로 바꿨다(나머지는 동일).
exec ./entrypoint.sh ./run.sh
