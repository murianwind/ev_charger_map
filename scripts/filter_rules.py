"""충전소 제외 규칙(scripts/filter_rules.json) 로더.

제외 키워드를 코드에 박아 두면 키워드가 늘 때마다 오탐(공개 충전소까지 빠짐)
위험이 커지는데도 그 근거와 영향을 한눈에 보기 어렵다. 그래서 키워드마다 "왜
넣었는지"를 적은 데이터 파일로 분리했다. 이 모듈은 파일을 읽어 문구를 찾아주기만
하고, 환경공단 API가 어떻게 생겼는지는 모른다.

- non_open_keywords: limitYn=N인 충전소의 이용제한 사유/이용시간 문구에 있으면 제외
- benign_phrases: 키워드를 포함하지만 실제로는 공개를 뜻하는 문구. 키워드를 찾기 전에
  텍스트에서 먼저 지운다("전기차 전용 주차구역"이 "전용" 때문에 빠지지 않게)
- restricted_name_keywords: 충전소 이름에 있으면 제외(kindDetail로 못 거르는 시설)
"""
import json
from dataclasses import dataclass
from pathlib import Path

RULES_PATH = Path(__file__).with_name("filter_rules.json")


@dataclass(frozen=True)
class Rule:
    text: str
    reason: str


@dataclass(frozen=True)
class FilterRules:
    non_open: tuple
    benign_phrases: tuple
    restricted_names: tuple

    def strip_benign(self, text):
        """text에서 예외 문구를 지운다(키워드를 찾기 전에 쓴다)."""
        for phrase in self.benign_phrases:
            text = text.replace(phrase.text, " ")
        return text

    def non_open_match(self, text):
        """text에서 처음 걸리는 제외 키워드의 Rule을 돌려준다(없으면 None)."""
        cleaned = self.strip_benign(text)
        return next((rule for rule in self.non_open if rule.text in cleaned), None)

    def rescued_phrases(self, text):
        """예외 문구 덕분에 제외를 면한 경우 text에 든 예외 문구의 Rule을 모두 돌려준다(아니면 빈 튜플).

        예외 문구를 지우기 전에는 키워드에 걸리는데 지운 뒤에는 걸리지 않을 때만 해당한다.
        문구가 둘 이상 겹쳐 있으면 하나만 지워서는 면하지 못하므로 전부 돌려준다.
        예외 문구는 "공개"로 보는 쪽으로만 판정을 바꾸므로, 이런 충전소가 실제로 공개인지
        (예: '전기차 전용'이 입주민 전용 구역을 뜻하는 경우가 아닌지) 로그로 점검한다.
        """
        if self.non_open_match(text) is not None:
            return ()
        if not any(rule.text in text for rule in self.non_open):
            return ()
        return tuple(phrase for phrase in self.benign_phrases if phrase.text in text)

    def restricted_name_match(self, name):
        """충전소 이름에서 처음 걸리는 제외 시설명 Rule을 돌려준다(없으면 None)."""
        return next((rule for rule in self.restricted_names if rule.text in name), None)


def load_rules(path=RULES_PATH):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return FilterRules(
        non_open=tuple(Rule(e["keyword"], e["reason"]) for e in data["non_open_keywords"]),
        benign_phrases=tuple(Rule(e["phrase"], e["reason"]) for e in data["benign_phrases"]),
        restricted_names=tuple(Rule(e["keyword"], e["reason"]) for e in data["restricted_name_keywords"]),
    )
