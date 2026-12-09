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

# 저장소 쓰기 권한이 있는 토큰이 든 파일이다. 토큰이 느슨한 권한의 파일에 한 순간이라도
# 들어가면 안 된다. 컨테이너를 재시작(재생성이 아님)하면 예전 권한(644)으로 만든 파일이
# 그대로 남아 있는데, 거기에 덮어쓰면 권한은 그대로이므로 쓰는 동안 새 토큰이 644 파일에
# 들어간다. 그래서 같은 폴더에 600 임시 파일(mktemp는 항상 600으로 만든다)을 만들어 다 쓴 뒤
# 제자리로 옮긴다. 옮기기(rename)는 한 번에 일어나서 읽는 쪽이 쓰다 만 파일을 볼 일도 없다.
umask 077

# 정상 종료나 오류 종료는 아래 trap이 임시 파일을 지우지만, SIGKILL이나 전원 차단으로 끝난
# 이전 실행은 토큰이 든 임시 파일(600이라 노출은 아니다)을 남길 수 있다. 다음 시작 때 치운다.
# 임시 파일 이름은 `<출력 파일>.tmp.` + 6글자로 정해 두었고, 정확히 이 모양인 것만 지운다
# (`environment.backup` 같은 다른 용도의 파일이 6글자 접미사에 걸려 지워지지 않게).
rm -f -- "${OUT}".tmp.??????

TMP_FILE=$(mktemp "${OUT}.tmp.XXXXXX")
trap 'rm -f -- "$TMP_FILE"' EXIT
{
  echo "ACCESS_TOKEN=${ACCESS_TOKEN}"
  echo "REPO_URL=${REPO_URL}"
  echo "RUNNER_NAME=${RUNNER_NAME}"
  echo "DISCORD_WEBHOOK_URL=${DISCORD_WEBHOOK_URL:-}"
} > "$TMP_FILE"
mv -f -- "$TMP_FILE" "$OUT"
