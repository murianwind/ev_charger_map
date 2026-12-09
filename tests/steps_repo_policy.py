"""저장소 구성 파일이 지켜야 할 약속(이미지 고정, 배포 파일 누락 방지 등)의 스텝."""
import re
import types

import pytest
import yaml
from pytest_bdd import then, when

from support import REPO_ROOT

STACK = REPO_ROOT / "combined-stack"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"


@pytest.fixture
def policy_case():
    return types.SimpleNamespace(
        base_image=None, dependabot=None, copied=None, sourced=None, workflows=None, scripts=None, chmod_names=None
    )


@when("combined-stack/Dockerfile의 베이스 이미지를 읽으면")
def read_base_image(policy_case):
    dockerfile = (STACK / "Dockerfile").read_text(encoding="utf-8")
    policy_case.base_image = re.search(r"^FROM\s+(\S+)", dockerfile, re.MULTILINE).group(1)


@then("베이스 이미지에는 latest 태그가 없다")
def no_latest_tag(policy_case):
    assert ":latest" not in policy_case.base_image


@then("베이스 이미지는 버전 태그와 sha256 digest로 고정되어 있다")
def pinned_by_tag_and_digest(policy_case):
    assert re.fullmatch(r"[\w./-]+:\d+(\.\d+)+@sha256:[0-9a-f]{64}", policy_case.base_image), policy_case.base_image


@when(".github/dependabot.yml을 읽으면")
def read_dependabot(policy_case):
    path = REPO_ROOT / ".github" / "dependabot.yml"
    policy_case.dependabot = yaml.safe_load(path.read_text(encoding="utf-8"))


@then("docker 생태계의 /combined-stack 디렉터리가 매주 갱신 대상이다")
def dependabot_watches_docker(policy_case):
    updates = policy_case.dependabot["updates"]
    assert any(
        u["package-ecosystem"] == "docker" and u["directory"] == "/combined-stack"
        and u["schedule"]["interval"] == "weekly"
        for u in updates
    ), updates


@when("Dockerfile의 COPY 목록을 읽으면")
def read_copy_list(policy_case):
    dockerfile = (STACK / "Dockerfile").read_text(encoding="utf-8")
    policy_case.copied = re.findall(r"^COPY\s+(\S+)\s+\S+", dockerfile, re.MULTILINE)


@then("복사 원본은 모두 combined-stack 안에 있다")
def copy_sources_exist(policy_case):
    assert policy_case.copied
    for source in policy_case.copied:
        assert (STACK / source).exists(), source


@when("combined-stack 스크립트들이 source하는 파일을 모으면")
def collect_sourced_files(policy_case):
    sourced = set()
    for script in STACK.glob("*.sh"):
        sourced.update(re.findall(r'^\s*(?:\.|source)\s+"[^"]*/([\w.-]+\.sh)"', script.read_text(encoding="utf-8"), re.MULTILINE))
    policy_case.sourced = sourced
    policy_case.copied = [
        source.split("/")[-1]
        for source in re.findall(r"^COPY\s+(\S+)\s+\S+", (STACK / "Dockerfile").read_text(encoding="utf-8"), re.MULTILINE)
    ]


@then("그 파일은 모두 Dockerfile에서 복사된다")
def sourced_files_are_copied(policy_case):
    assert policy_case.sourced, "source하는 파일을 하나도 찾지 못했습니다(정규식이 낡았을 수 있음)"
    assert policy_case.sourced <= set(policy_case.copied), policy_case.sourced - set(policy_case.copied)


@when("combined-stack의 셸 스크립트를 모으면")
def collect_stack_scripts(policy_case):
    policy_case.scripts = {path.name for path in STACK.glob("*.sh")}
    dockerfile = (STACK / "Dockerfile").read_text(encoding="utf-8")
    policy_case.copied = [name.split("/")[-1] for name in re.findall(r"^COPY\s+(\S+)\s+\S+", dockerfile, re.MULTILINE)]
    chmod_args = " ".join(re.findall(r"chmod \+x ([^&\n]*)", dockerfile.replace("\\\n", " ")))
    policy_case.chmod_names = {path.split("/")[-1] for path in chmod_args.split()}


@then("그 스크립트는 모두 Dockerfile에서 복사되고 실행 권한이 주어진다")
def stack_scripts_are_shipped(policy_case):
    assert policy_case.scripts
    # source로 불러 쓰는 도우미(secure_curl.sh)는 실행할 일이 없어 chmod 대상이 아니다.
    sourced_only = {"secure_curl.sh"}
    for name in policy_case.scripts:
        assert name in policy_case.copied, f"{name}이 Dockerfile에서 복사되지 않음"
        if name not in sourced_only:
            assert name in policy_case.chmod_names, f"{name}에 chmod +x가 없음"


@when("update-chargers.yml과 update-status.yml을 읽으면")
def read_runner_workflows(policy_case):
    policy_case.workflows = {
        name: yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
        for name in ("update-chargers.yml", "update-status.yml")
    }


@then("둘 다 쿨다운 기록 경로를 작업 공간의 부모 폴더로 지정한다")
def cooldown_file_in_workspace_parent(policy_case):
    for name, workflow in policy_case.workflows.items():
        (job,) = workflow["jobs"].values()
        value = job["env"]["EV_QUOTA_COOLDOWN_FILE"]
        assert value == "${{ github.workspace }}/../.ev_quota_cooldown", (name, value)
