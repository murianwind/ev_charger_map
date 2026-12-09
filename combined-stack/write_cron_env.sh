#!/bin/bash
# cron은 로그인 셸이 아니라 환경변수를 못 물려받는다. trigger_workflow.sh,
# check_runner_health.sh, retry_failed_update.sh가 GitHub API를 호출할 때 필요한
# 값들을 컨테이너가 시작할 때 파일로 내보내 둔다(crontab의 각 줄이 `. 파일`로 읽는다).
# DISCORD_WEBHOOK_URL은 선택 사항(비어 있으면 알림 생략).
#
# 사용법: write_cron_env.sh <출력 파일>   (운영에서는 /etc/environment)
set -e

OUT="${1:?사용법: write_cron_env.sh <출력 파일>}"

: "${ACCESS_TOKEN:?ACCESS_TOKEN 환경변수가 필요합니다 (러너 등록 + 워크플로 dispatch 겸용)}"
: "${REPO_URL:?REPO_URL 환경변수가 필요합니다 (예: https://github.com/Murianwind/ev_charger_map)}"
: "${RUNNER_NAME:?RUNNER_NAME 환경변수가 필요합니다 (헬스체크가 이 이름으로 러너 상태를 조회함)}"

# 저장소 쓰기 권한이 있는 토큰이 든 파일이다. 만든 뒤에 권한을 줄이면 그 사이에 다른
# 사용자가 읽을 수 있으므로, 만들 때부터 소유자만 읽고 쓰게 umask를 먼저 좁힌다.
umask 077
{
  echo "ACCESS_TOKEN=${ACCESS_TOKEN}"
  echo "REPO_URL=${REPO_URL}"
  echo "RUNNER_NAME=${RUNNER_NAME}"
  echo "DISCORD_WEBHOOK_URL=${DISCORD_WEBHOOK_URL:-}"
} > "$OUT"

# 컨테이너를 재시작(재생성이 아님)하면 예전 권한(644)으로 만들어진 파일이 그대로 남아 있고,
# 덮어쓰기는 기존 파일의 권한을 바꾸지 않으므로 여기서 한 번 더 조인다.
chmod 600 "$OUT"
