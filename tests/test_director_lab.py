"""Run the portable Director Lab checks as part of GeoAccess PR CI."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "director_lab"


def test_director_lab():
    node = shutil.which("node")
    if not node or int(subprocess.check_output(
        [node, "-p", "process.versions.node.split('.')[0]"], text=True, timeout=10
    )) < 22:
        pytest.skip("Director Lab requires Node >= 22")
    for args in (["--check", "web/app.mjs"], ["--test", "engine.test.mjs"],
                 ["director.mjs", "verify"]):
        subprocess.run([node, *args], cwd=ROOT, check=True, timeout=60)
