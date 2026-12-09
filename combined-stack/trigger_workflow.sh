#!/bin/bash
# GitHub Actions workflow_dispatch를 API로 호출한다. 실제 작업(스크립트 실행,
# git commit/push)은 이 컨테이너가 아니라 self-hosted 러너로 그 워크플로를
# 받아서 처리한다 — 그래서 매 실행이 GitHub Actions 탭에 정상적인 실행
# 기록(로그, 성공/실패, 소요시간)으로 남는다.
#
# 사용법: trigger_workflow.sh <workflow-file.yml> [inputs JSON 객체]
#   예) trigger_workflow.sh update-chargers.yml '{"retry_pending":"true"}'
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
. "${SCRIPT_DIR}/secure_curl.sh"

: "${ACCESS_TOKEN:?ACCESS_TOKEN 환경변수가 필요합니다}"
: "${REPO_URL:?REPO_URL 환경변수가 필요합니다}"

USAGE="사용법: trigger_workflow.sh <workflow-file.yml> [inputs JSON 객체]"
WORKFLOW_FILE="${1:-}"
INPUTS_JSON="${2:-}"  # 워크플로 inputs (없으면 빈 객체)
[ -n "$INPUTS_JSON" ] || INPUTS_JSON='{}'

# 워크플로 파일 이름은 주소의 일부가 되므로 파일 이름 모양만 받는다.
if ! [[ "$WORKFLOW_FILE" =~ ^[A-Za-z0-9._-]+\.ya?ml$ ]]; then
  echo "$USAGE" >&2
  exit 1
fi

# inputs는 JSON 객체여야 한다. 문자열을 이어붙이지 않고 jq로 검증하면서 요청
# 본문까지 만든다(잘못된 값이 본문에 다른 필드를 끼워 넣지 못하게).
if ! REQUEST_BODY=$(jq -cn --argjson inputs "$INPUTS_JSON" '
    if ($inputs | type) == "object" then {ref: "main", inputs: $inputs}
    else error("inputs는 JSON 객체여야 합니다") end' 2> /dev/null); then
  echo "[trigger] inputs가 JSON 객체가 아닙니다: ${INPUTS_JSON}" >&2
  exit 1
fi

REPO_PATH="${REPO_URL#https://github.com/}"  # OWNER/REPO 형태로 정리

# 응답 본문은 실행마다 새 임시 파일에 받는다. 고정 경로를 쓰면 cron 실행이
# 겹칠 때 서로의 응답을 덮어쓰고, 실패 때 엉뚱한 응답이 출력된다.
RESPONSE_FILE=$(mktemp)
trap 'rm -f "$RESPONSE_FILE"' EXIT

# 연결 자체가 안 되면 curl이 0이 아닌 코드로 끝난다. set -e로 조용히 죽지
# 않고 아래에서 "dispatch 실패"로 로그가 남도록 여기서는 넘어간다.
HTTP_STATUS=$(github_api_curl \
  "https://api.github.com/repos/${REPO_PATH}/actions/workflows/${WORKFLOW_FILE}/dispatches" \
  -X POST -o "$RESPONSE_FILE" -w "%{http_code}" -d "$REQUEST_BODY") || true

if [ "$HTTP_STATUS" = "204" ]; then
  echo "[trigger] ${WORKFLOW_FILE} dispatch 성공"
else
  echo "[trigger] ${WORKFLOW_FILE} dispatch 실패 (HTTP ${HTTP_STATUS})"
  cat "$RESPONSE_FILE"
  exit 1
fi
