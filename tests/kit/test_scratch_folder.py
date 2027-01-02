"""The kit's tests run in a checkout that has no tmp/ yet."""
from __future__ import annotations

import shutil
import subprocess


def test_a_fresh_checkout_needs_no_tmp_folder(tmp_path, kit_root):
    checkout = tmp_path / "checkout"
    tests = checkout / "tests" / "kit"
    tests.mkdir(parents=True)
    for name in ("__init__.py", "conftest.py"):
        shutil.copy(kit_root / "tests" / "kit" / name, tests / name)
    (tests / "test_one.py").write_text("def test_one(tmp_path):\n    assert tmp_path.is_dir()\n")
    (checkout / "pytest.ini").write_text("[pytest]\naddopts = --basetemp=tmp/pytest\n")
    for target in ([], ["tests/kit/test_one.py"]):
        shutil.rmtree(checkout / "tmp", ignore_errors=True)
        done = subprocess.run(["python3", "-m", "pytest", "-q", *target], cwd=checkout,
                              capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stdout
