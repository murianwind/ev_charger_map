"""저장소 구성 파일이 지켜야 할 약속의 스텝.

집 러너 스택(이미지 고정, 배포 파일 누락 방지)의 규칙은 home-runners 저장소로 옮겼다.
"""
import types

import pytest
import yaml
from pytest_bdd import then, when

from support import REPO_ROOT

WORKFLOWS = REPO_ROOT / ".github" / "workflows"


@pytest.fixture
def policy_case():
    return types.SimpleNamespace(workflows=None)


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


@when("저장소의 워크플로 파일들을 읽으면")
def read_all_workflows(policy_case):
    policy_case.workflows = {
        path.name: yaml.safe_load(path.read_text(encoding="utf-8")) for path in WORKFLOWS.glob("*.yml")
    }


def _run_lines(workflow):
    return [step.get("run", "") for job in workflow["jobs"].values() for step in job["steps"]]


@then("tests.yml은 드롭다운 어긋남을 --check로 검사한다")
def tests_check_dropdown(policy_case):
    assert "python scripts/sync_region_day_options.py --check" in _run_lines(policy_case.workflows["tests.yml"])


@then("드롭다운을 자동으로 고쳐 커밋하는 워크플로는 없다")
def no_dropdown_autocommit(policy_case):
    # 워크플로 파일을 고쳐 push하려면 workflows 권한 토큰이 필요해 자동 커밋은 늘 거부됐다(#17).
    for name, workflow in policy_case.workflows.items():
        for line in _run_lines(workflow):
            assert not ("sync_region_day_options.py" in line and "--check" not in line), name
