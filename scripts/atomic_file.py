"""JSON 파일을 원자적으로 바꿔 쓰는 공용 도구.

파일을 직접 덮어쓰다 중간에 실패하면(디스크 가득 참, 작업 취소 등) 잘린 파일이
남고, 그 파일이 그대로 커밋될 수 있다. 같은 폴더의 임시 파일에 다 쓴 뒤
os.replace로 한 번에 바꾸면, 실패해도 기존 파일은 그대로 남는다.
"""
import json
import os
import tempfile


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
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise
