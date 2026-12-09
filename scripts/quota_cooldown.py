"""일일 API 호출 한도 초과 시, 다음날 자정(KST)까지 재시도를 쉬는 쿨다운
상태를 관리한다. 특정 API를 몰라도 되는 범용 로직이라 여러 API에 재사용
가능하다 (지금은 gov_charger_api에서만 쓴다).

기록 파일은 러너 컨테이너를 다시 만들어도 남는 곳(러너 작업 폴더 볼륨)에 둬야
한도 초과 직후에 API를 또 부르지 않는다. 그 경로는 워크플로가 환경변수
EV_QUOTA_COOLDOWN_FILE로 정해 준다. 환경변수가 없으면(로컬 실행 등) 임시 폴더를
쓴다 — 이때는 컨테이너/PC를 다시 켜면 기록이 사라질 수 있다.
"""
import os
import tempfile
from datetime import datetime, timedelta

from kst_time import now_kst

COOLDOWN_FILENAME = ".ev_quota_cooldown"


def default_cooldown_path(env=None):
    """쿨다운 기록 파일 경로. env(기본: os.environ)의 EV_QUOTA_COOLDOWN_FILE이 우선이다."""
    env = os.environ if env is None else env
    return env.get("EV_QUOTA_COOLDOWN_FILE") or os.path.join(tempfile.gettempdir(), COOLDOWN_FILENAME)


COOLDOWN_FILE = default_cooldown_path()


def _warn(message):
    print(f"경고: {message}")


def in_cooldown():
    try:
        with open(COOLDOWN_FILE, encoding="utf-8") as f:
            until_str = f.read().strip()
    except FileNotFoundError:
        return False  # 기록이 없다 = 한도 초과가 걸린 적 없다(정상)
    except OSError as err:
        _warn(f"쿨다운 기록을 읽지 못했습니다({err}) — 쿨다운이 아닌 것으로 봅니다")
        return False

    try:
        until = datetime.fromisoformat(until_str)
    except ValueError:
        until = None
    if until is None or until.tzinfo is None:
        # 시간대 없는 값은 now_kst()(시간대 있음)와 비교하면 예외가 난다.
        _warn(f"쿨다운 기록 형식이 올바르지 않아 무시합니다: {COOLDOWN_FILE}")
        return False
    if now_kst() < until:
        # 기록 위치를 남겨 두면, 컨테이너를 다시 만든 뒤에도 기록이 남았는지(볼륨 경로가
        # 맞는지) 로그만 보고 확인할 수 있다.
        print(f"쿨다운 기록 확인: {until.isoformat()}까지 ({COOLDOWN_FILE})")
        return True
    return False


def start_cooldown():
    """다음날 자정(KST)까지 쿨다운을 걸고, 그 시각을 반환한다.

    기록을 저장하지 못해도 예외를 내지 않는다 — 한도 초과를 감지한 직후라
    호출부가 이 반환값으로 정상 종료 처리를 해야 하기 때문이다.
    """
    tomorrow_midnight = (now_kst() + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    try:
        directory = os.path.dirname(COOLDOWN_FILE)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(COOLDOWN_FILE, "w", encoding="utf-8") as f:
            f.write(tomorrow_midnight.isoformat())
        print(f"쿨다운 기록 저장: {tomorrow_midnight.isoformat()}까지 ({COOLDOWN_FILE})")
    except OSError as err:
        _warn(f"쿨다운 기록을 저장하지 못했습니다({err}) — 다음 실행에서 한도 초과를 다시 확인하게 됩니다")
    return tomorrow_midnight
