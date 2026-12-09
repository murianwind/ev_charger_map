#!/bin/bash
# 다른 스크립트가 `. "$(dirname "$0")/secure_curl.sh"`로 불러 쓰는 curl 도우미.
#
# 토큰이나 웹훅 주소 같은 비밀을 curl 명령행 인자로 넘기면 같은 호스트의 `ps`나
# /proc/<pid>/cmdline에서 그대로 보인다. 그래서 비밀이 든 주소와 헤더는 curl 설정
# 형식(`url = "..."`, `header = "..."`)으로 만들어 표준입력(`curl -K -`)으로
# 넘긴다. printf는 셸 내장 명령이라 새 프로세스의 인자로도 남지 않는다.
#
# `set -u`를 켠 스크립트에서는 쓰지 않는다(빈 배열 확장이 bash 4.4 미만에서 오류).

# 설정 문법이 깨지거나 다른 설정 줄이 끼어들 수 있는 문자(큰따옴표, 역슬래시,
# 줄바꿈)가 든 값은 거부한다.
_secure_curl_check() {
  local value
  for value in "$@"; do
    case "$value" in
      *\"* | *\\* | *$'\n'* | *$'\r'*)
        echo "[curl] 주소나 헤더에 큰따옴표, 역슬래시, 줄바꿈을 넣을 수 없습니다" >&2
        return 1
        ;;
    esac
  done
}

# 사용법: secure_curl <주소> [<헤더> ...] -- [curl 옵션 ...]
#   예) secure_curl "$URL" "Authorization: Bearer $TOKEN" -- -X POST -d "$BODY"
# 주소와 헤더(비밀이 든 값)는 표준입력으로, 뒤의 옵션(비밀이 없는 값)은 명령행으로 간다.
secure_curl() {
  local url="$1"
  shift
  local headers=()
  while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
    headers+=("$1")
    shift
  done
  [ "${1:-}" = "--" ] && shift

  _secure_curl_check "$url" "${headers[@]}" || return 1

  local config header
  config=$(printf 'url = "%s"' "$url")
  for header in "${headers[@]}"; do
    config+=$'\n'$(printf 'header = "%s"' "$header")
  done
  printf '%s\n' "$config" | curl -s --max-time 30 -K - "$@"
}

# 사용법: github_api_curl <주소> [curl 옵션 ...]   (ACCESS_TOKEN 필요)
github_api_curl() {
  local url="$1"
  shift
  secure_curl "$url" "Authorization: Bearer ${ACCESS_TOKEN}" "Accept: application/vnd.github+json" -- "$@"
}
