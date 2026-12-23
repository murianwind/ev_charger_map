"""JSON 파일을 원자적으로 바꿔 쓰는 공용 도구.

파일을 직접 덮어쓰다 중간에 실패하면(디스크 가득 참, 작업 취소 등) 잘린 파일이
남고, 그 파일이 그대로 커밋될 수 있다. 같은 폴더의 임시 파일에 다 쓴 뒤
os.replace로 한 번에 바꾸면, 실패해도 기존 파일은 그대로 남는다.
"""
import json
import os
import stat
import tempfile

# 새 파일 기본 권한: 소유자 읽기·쓰기, 나머지 읽기(웹 서버 등 다른 사용자가 읽을 수 있게).
_DEFAULT_MODE = 0o644


def _target_mode(path):
    """바꿔 넣을 파일이 가질 권한. 기존 파일이 있으면 그 권한을 그대로 쓴다."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        return _DEFAULT_MODE


def write_json_atomic(path, data, *, trailing_newline=False, **dump_kwargs):
    """data를 path에 JSON으로 쓴다. 쓰는 도중 실패하면 기존 파일을 건드리지 않고
    임시 파일을 지운 뒤 예외를 그대로 올린다."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=folder, prefix=f".{os.path.basename(path)}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, **dump_kwargs)
            if trailing_newline:
                f.write("\n")
        # mkstemp는 0600으로 만들므로, 직접 덮어쓰던 때처럼 기존 권한을 유지한다.
        os.chmod(temp_path, _target_mode(path))
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise
