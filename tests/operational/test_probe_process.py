import json
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "status,strict,expected_code",
    [
        ("online", False, 0),
        ("offline", False, 0),
        ("offline", True, 1),
    ],
)
def test_probe_json_subprocess(
    status,
    strict,
    expected_code,
):
    script = """
from engine.telemetry import cli as telemetry
from engine.cli import cli

payload = {
    "status": "online",
    "requests": 3,
    "errors": 0,
    "telemetry_hotspots": [],
}

telemetry.query_server_status = lambda: (
    payload if STATUS == "online" else None
)

args = ["probe", "status", "--json-output"]

if STRICT:
    args.append("--strict")

cli(args=args)
"""

    script = script.replace("STATUS", repr(status))
    script = script.replace("STRICT", repr(strict))

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )

    assert result.returncode == expected_code, (
        f"STDOUT: {result.stdout!r}\n"
        f"STDERR: {result.stderr!r}"
    )

    payload = json.loads(result.stdout)

    assert payload["status"] == status