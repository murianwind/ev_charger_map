"""여러 스텝 모듈이 같이 쓰는 테스트 도구.

- 정부 API 가짜 응답 재료(gov_item, page, GATEWAY_ERROR, REGIONS)
- FakeCurl: PATH에 끼워 넣는 가짜 curl과 호출 기록 읽기
- GitSandbox: 원격(bare) 저장소 하나와 그 복제본 둘(러너, 다른 사람)
- run_shell: 셸 스크립트를 실제로 실행해 결과를 돌려주는 도우미
"""
import json
import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
FAKES_DIR = Path(__file__).parent / "fakes"

# 지역명 -> (zcode, 주소 앞부분, 위도, 경도). 좌표는 address_parser의 대략적인
# 시도 사각형 검증을 통과하는 값이어야 한다.
REGIONS = {
    "부산": ("26", "부산광역시 사상구 테스트로", 35.10, 129.00),
    "대전": ("30", "대전광역시 유성구 테스트로", 36.35, 127.40),
    "인천": ("28", "인천광역시 남동구 테스트로", 37.45, 126.70),
}

GATEWAY_ERROR = {
    "OpenAPI_ServiceResponse": {
        "cmmMsgHeader": {"errMsg": "SERVICE ERROR", "returnAuthMsg": "HTTP_ERROR", "returnReasonCode": "04"}
    }
}


def gov_item(region, index):
    """환경공단 getChargerInfo가 주는 item 하나(커넥터 하나)."""
    zcode, addr, lat, lng = REGIONS[region]
    return {
        "statId": f"NEW-{zcode}-{index}",
        "statNm": f"{region} 새 충전소 {index}",
        "chgerId": "01",
        "chgerType": "02",
        "addr": f"{addr} {index}",
        "lat": str(lat),
        "lng": str(lng),
        "limitYn": "N",
        "delYn": "N",
        "kindDetail": "B001",
        "stat": "2",
        "zcode": zcode,
    }


def page(items, total):
    return {"resultCode": "00", "totalCount": total, "items": {"item": items}}


class FakeCurl:
    """tests/fakes/curl이 읽고 쓰는 폴더를 관리한다."""

    def __init__(self, directory):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.set_plan([{"body": ""}])

    def set_plan(self, steps):
        (self.directory / "plan.json").write_text(json.dumps({"steps": steps}), encoding="utf-8")

    def calls(self):
        path = self.directory / "calls.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    @property
    def env(self):
        return {"FAKE_CURL_DIR": str(self.directory), "PATH": f"{FAKES_DIR}{os.pathsep}{os.environ['PATH']}"}


def run_shell(script, *args, env=None, cwd=None):
    """bash로 스크립트를 실행한다. 실패해도 예외 없이 CompletedProcess를 돌려준다."""
    merged = {**os.environ, **(env or {})}
    return subprocess.run(
        ["bash", str(script), *args], env=merged, cwd=cwd, capture_output=True, text=True, timeout=60
    )


_GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_TERMINAL_PROMPT": "0",
}
_TEST_AUTHOR = ("-c", "user.name=tester", "-c", "user.email=tester@example.com")


class GitSandbox:
    """commit_and_push.sh를 실제 git으로 시험하기 위한 임시 저장소 묶음."""

    def __init__(self, root):
        self.root = root
        self.origin = root / "origin.git"
        self.runner = root / "runner"
        self.rival = root / "rival"
        self.in_actions = True
        self.extra_env = {}
        self.result = None  # 마지막으로 실행한 스크립트의 결과

        self._git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        seed = root / "seed"
        self._git(root, "clone", "-q", str(self.origin), str(seed))
        for name in ("data.txt", "other.txt"):
            (seed / name).write_text("base\n", encoding="utf-8")
        self._git(seed, "add", ".")
        self._git(seed, *_TEST_AUTHOR, "commit", "-q", "-m", "init")
        self._git(seed, "push", "-q", "origin", "HEAD:main")
        for clone in (self.runner, self.rival):
            self._git(root, "clone", "-q", str(self.origin), str(clone))

    @staticmethod
    def _git(cwd, *args):
        return subprocess.run(
            ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env={**os.environ, **_GIT_ENV}
        ).stdout

    def rival_pushes(self, name, content):
        (self.rival / name).write_text(content + "\n", encoding="utf-8")
        self._git(self.rival, "add", name)
        self._git(self.rival, *_TEST_AUTHOR, "commit", "-q", "-m", f"rival edits {name}")
        self._git(self.rival, "push", "-q", "origin", "HEAD:main")

    def runner_edits(self, name, content):
        (self.runner / name).write_text(content + "\n", encoding="utf-8")

    def remote_file(self, name):
        return self._git(self.origin, "show", f"main:{name}")

    def remote_commit_count(self):
        return int(self._git(self.origin, "rev-list", "--count", "main").strip())

    def run_script(self, rerun_command, *files):
        merged = {**os.environ, **_GIT_ENV}
        merged.pop("GITHUB_ACTIONS", None)  # 시험을 돌리는 환경(CI)의 값이 새어 들지 않게 한다
        if self.in_actions:
            merged["GITHUB_ACTIONS"] = "true"
        merged.update(self.extra_env)
        return subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "commit_and_push.sh"), "test commit", rerun_command, *files],
            cwd=self.runner, env=merged, capture_output=True, text=True, timeout=60,
        )
