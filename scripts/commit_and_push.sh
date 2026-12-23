#!/usr/bin/env bash
# 워크플로 공용: 지정한 파일의 변경을 커밋해서 main에 push한다.
#
# 사용법: commit_and_push.sh "<커밋 메시지>" "<충돌 시 다시 돌릴 명령>" <파일>...
#
# push가 거부되면(그 사이 다른 실행이 main에 먼저 push한 경우) 먼저
# rebase로 우리 커밋을 최신 main 위에 올려 다시 push한다 — 서로 다른 파일을
# 고친 경우엔 이걸로 끝나고, API를 다시 호출할 필요가 없다.
# pull이 충돌 아닌 이유(네트워크 오류 등)로 실패하면 커밋을 그대로 두고 push를
# 다시 시도한다. 같은 파일을 고쳐 rebase가 충돌할 때만, 최신 main에서 "다시 돌릴 명령"을
# 처음부터 실행해 새로 커밋한다(우리 파일을 그대로 밀어넣으면 다른 실행이
# 반영한 내용을 덮어써버리기 때문).
#
# 종료 코드: push까지 끝났으면(또는 변경이 없으면) 0. 다시 돌린 명령이
# 실패했으면 결과는 push하되 그 명령의 종료 코드를 그대로 돌려준다.
# GitHub Actions 밖에서 실행하면 아무것도 건드리지 않고 2로 끝난다.
#
# 환경변수 COMMIT_PUSH_MAX_ATTEMPTS: push 시도 횟수(양의 정수, 기본 3). 아니면 2로 끝난다.
# 환경변수 COMMIT_PUSH_RETRY_DELAY_SEC: 충돌 아닌 pull 실패 뒤 기다릴 초(0 이상 정수, 기본 5).
# 시도를 다 쓴 마지막 반복에서 rebase가 충돌해 다시 실행했든(새 커밋 생성), rebase가
# 성공했든 그 커밋이 버려지지 않도록, 루프 뒤에 한 번 더 push한다. 이 마지막 push는
# 거부돼도 rebase를 다시 시도하지 않고 바로 실패로 끝낸다(보너스 시도).
set -uo pipefail

# rebase가 충돌하면 `git reset --hard origin/main`으로 작업 트리를 통째로 되돌린다.
# 러너의 일회용 작업 폴더에서는 문제가 없지만 로컬 작업 폴더에서 실수로 돌리면 커밋하지
# 않은 변경과 로컬 커밋이 사라지므로, Actions가 아니면 시작하기 전에 거부한다.
if [ "${GITHUB_ACTIONS:-}" != "true" ]; then
  echo "오류: 이 스크립트는 GitHub Actions 안에서만 실행합니다(충돌 시 git reset --hard로 작업 트리를 초기화함)." >&2
  exit 2
fi

case "${COMMIT_PUSH_RETRY_DELAY_SEC:-5}" in
  "" | *[!0-9]*)
    echo "오류: COMMIT_PUSH_RETRY_DELAY_SEC는 0 이상의 정수여야 합니다: ${COMMIT_PUSH_RETRY_DELAY_SEC:-}" >&2
    exit 2
    ;;
esac

case "${COMMIT_PUSH_MAX_ATTEMPTS:-3}" in
  0 | *[!0-9]*)
    echo "오류: COMMIT_PUSH_MAX_ATTEMPTS는 양의 정수여야 합니다: ${COMMIT_PUSH_MAX_ATTEMPTS:-}" >&2
    exit 2
    ;;
esac

MESSAGE="$1"
RERUN_COMMAND="$2"
shift 2
FILES=("$@")
MAX_PUSH_ATTEMPTS="${COMMIT_PUSH_MAX_ATTEMPTS:-3}"
RETRY_DELAY_SEC="${COMMIT_PUSH_RETRY_DELAY_SEC:-5}"

git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"

# 변경이 있으면 커밋한다. 커밋할 게 없으면 1을 반환한다.
commit_changes() {
  git add -- "${FILES[@]}"
  if git diff --cached --quiet; then
    return 1
  fi
  git commit -q -m "$MESSAGE"
}

# rebase가 진행 중이고 충돌(병합되지 않은) 파일이 있으면 0을 반환한다.
rebase_has_conflicts() {
  local rebase_merge rebase_apply
  rebase_merge=$(git rev-parse --git-path rebase-merge)
  rebase_apply=$(git rev-parse --git-path rebase-apply)
  if [ ! -d "$rebase_merge" ] && [ ! -d "$rebase_apply" ]; then
    return 1
  fi
  [ -n "$(git diff --name-only --diff-filter=U)" ]
}

if ! commit_changes; then
  echo "변경 없음, 커밋 생략"
  exit 0
fi

rerun_status=0
for attempt in $(seq 1 "$MAX_PUSH_ATTEMPTS"); do
  if git push origin HEAD:main; then
    exit "$rerun_status"
  fi
  echo "push 거부됨(${attempt}/${MAX_PUSH_ATTEMPTS}) — 최신 main 위로 rebase 후 다시 시도합니다."

  if git pull --rebase origin main; then
    continue
  fi

  # pull은 네트워크 오류 같은 충돌 아닌 이유로도 실패한다. rebase가 실제로 진행
  # 중이고 충돌 파일이 있을 때만 처음부터 다시 실행하고, 그 밖의 실패는 우리
  # 커밋을 그대로 둔 채 다음 push 시도로 넘긴다(API를 다시 부를 필요가 없다).
  if ! rebase_has_conflicts; then
    echo "pull 실패(충돌 아님) — 우리 커밋을 그대로 두고 push를 다시 시도합니다."
    git rebase --abort >/dev/null 2>&1 || true
    # 네트워크 오류가 잠깐 이어지는 동안 남은 시도를 곧바로 다 쓰지 않게 잠시 기다린다.
    sleep "$RETRY_DELAY_SEC"
    continue
  fi

  echo "rebase 충돌 — 최신 main에서 처음부터 다시 실행합니다: ${RERUN_COMMAND}"
  git rebase --abort || true
  git fetch origin main
  git reset --hard origin/main
  bash -c "$RERUN_COMMAND"
  rerun_status=$?
  if ! commit_changes; then
    echo "다시 실행한 결과 변경 없음, 커밋 생략"
    exit "$rerun_status"
  fi
done

# 마지막 시도에서 rebase가 충돌하면 다시 실행해 새로 커밋만 하고 루프가 끝난다.
# 그 커밋을 버리지 않도록 마지막으로 한 번 더 push한다.
if git push origin HEAD:main; then
  exit "$rerun_status"
fi

echo "오류: ${MAX_PUSH_ATTEMPTS}번 시도 후 마지막 push도 실패했습니다(다시 실행한 명령의 종료 코드: ${rerun_status})." >&2
exit 1
