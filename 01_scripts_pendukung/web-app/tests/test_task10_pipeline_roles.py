"""Uji normalisasi overwrite di batas pipeline tanpa menjalankan job nyata.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task10_pipeline_roles.py`.
Memakai folder sementara dan fungsi AST terisolasi; tidak menyentuh data produksi.
"""
import ast
import io
import json
import tempfile
import threading as real_threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

APP = Path(__file__).resolve().parents[1]


def load(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = {"__name__": "task10_test"}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
    return ns[name]


def main():
    start_pipeline = load(APP / "timemark_engine" / "pipeline_runner.py", "start_pipeline")
    handle_start = load(APP / "run_desktop_webview.py", "_handle_timemark_start")

    class FakeThread:
        calls = []

        def __init__(self, *, target=None, args=(), daemon=None):
            FakeThread.calls.append(args)

        def start(self):
            pass

    pipeline_runner = SimpleNamespace(start_pipeline=start_pipeline)
    threading = SimpleNamespace(Thread=FakeThread)
    invalidation = Mock()
    execute = Mock()
    log = lambda *a, **k: None
    globals_update = {
        "pipeline_runner": pipeline_runner,
        "threading": threading,
        "_invalidate_timemark_photos_cache": invalidation,
        "_execute_pipeline_task": execute,
        "_log": log,
    }

    # Beri namespace global fungsi yang dimuat agar nama-nama di atas terlihat.
    start_pipeline.__globals__.update(globals_update)
    handle_start.__globals__.update(globals_update)

    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src"
        src.mkdir()
        dst = Path(td) / "new"
        for activity, mode in [("pemeriksaan", "single"), ("perawatan", "single"), ("perawatan", "dual")]:
            for value in (False, "false", "true", 1, None, True):
                FakeThread.calls.clear()
                inp = {
                    "activityType": activity,
                    "sourceDir": str(src),
                    "targetDir": td,
                    "steps": ["5"],
                    "mode": mode,
                    "mergedDir": str(dst),
                    "overwriteOriginal": value,
                }
                data = json.dumps(inp).encode()
                reply = Mock()
                handle_start(SimpleNamespace(
                    headers={"Content-Length": len(data)},
                    rfile=io.BytesIO(data),
                    _json=reply,
                ))
                result = reply.call_args.args[0]
                if not result.get("ok"):
                    assert not FakeThread.calls, (activity, mode, value, result)
                    continue
                args = FakeThread.calls[0]
                expected = value is True and mode == "single"
                assert args[6] is expected, (activity, mode, value, args[6])
                if activity == "pemeriksaan":
                    assert args[3] == str(src if expected else dst), (value, args[3])
                assert not dst.exists(), "start handler tidak boleh membuat folder tujuan"
    print("test_task10_pipeline_roles: PASS")


if __name__ == "__main__":
    main()
