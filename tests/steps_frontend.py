"""docs/index.html 안의 순수 함수를 Node로 직접 실행해 검증하는 스텝.

브라우저나 DOM 없이 함수 소스만 잘라서 돌린다. Node가 없는 환경에서는 건너뛴다.
"""
import json
import os
import shutil
import subprocess
import types

import pytest
from pytest_bdd import parsers, then, when

from support import REPO_ROOT

INDEX_HTML = REPO_ROOT / "docs" / "index.html"


def _function_source(name):
    """index.html에서 `function name(...) { ... }` 한 덩어리를 중괄호 짝으로 잘라낸다."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    start = html.index(f"function {name}(")
    depth, index = 0, html.index("{", start)
    while True:
        depth += {"{": 1, "}": -1}.get(html[index], 0)
        if depth == 0:
            return html[start : index + 1]
        index += 1


def _run_js(function_names, expression):
    node = shutil.which("node")
    if node is None:
        # CI에서 Node가 사라졌는데 조용히 건너뛰면 화면 함수 검증이 통째로 빠진다.
        if os.environ.get("CI"):
            pytest.fail("CI에 Node.js가 없습니다")
        pytest.skip("Node.js가 없어 화면 함수 시나리오를 건너뜁니다")
    code = "\n".join(_function_source(n) for n in function_names)
    code += f"\nconsole.log(JSON.stringify({expression}));"
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout
    return json.loads(out)


@pytest.fixture
def js_case():
    return types.SimpleNamespace(result=None)


@when(parsers.re(r"문자열 '(?P<text>.*)'을 이스케이프하면"))
def escape_text(js_case, text):
    js_case.result = _run_js(["escapeHtml"], f"escapeHtml({json.dumps(text)})")


@when("빈 문자열을 이스케이프하면")
def escape_empty(js_case):
    js_case.result = _run_js(["escapeHtml"], 'escapeHtml("")')


@then(parsers.re(r"이스케이프 결과는 '(?P<expected>.*)'이다"))
def escape_result(js_case, expected):
    assert js_case.result == expected


@when(parsers.re(r"자바스크립트 값 '(?P<expression>.*)'을 표시용 문자열로 바꾸면"))
def to_display_text(js_case, expression):
    js_case.result = _run_js(["escapeHtml", "textOrDash"], f"textOrDash({expression})")


@then(parsers.re(r"표시용 문자열은 '(?P<expected>.*)'이다"))
def display_text_result(js_case, expected):
    assert js_case.result == expected
