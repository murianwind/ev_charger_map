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
