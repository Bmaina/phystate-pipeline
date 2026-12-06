import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(field, tmp_path):
    out = tmp_path / f"{field}.json"
    cmd = [sys.executable, "-m", "phystate.cli", "verify",
           "--claim", os.path.join(ROOT, "examples", f"claim_{field}.json"),
           "--sources", os.path.join(ROOT, "examples", "sources.json"),
           "--config", os.path.join(ROOT, "examples", "config_with_rules.json"),
           "--out", str(out)]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": ROOT})
    assert p.returncode == 0, p.stderr
    return json.loads(out.read_text())


def test_example_planted_field_supported_using_five_source_types(tmp_path):
    r = run("F-001", tmp_path)
    kinds = {e["kind"] for e in r["evidence_used"]}
    assert r["verdict"] == "Supported"
    assert kinds >= {"satellite_optical", "weather", "iot_sensor", "drone", "enterprise"}


def test_example_unplanted_field_conflicted(tmp_path):
    assert run("F-002", tmp_path)["verdict"] == "Conflicted"


def test_cli_reports_bad_input_with_exit_code_2(tmp_path):
    p = subprocess.run([sys.executable, "-m", "phystate.cli", "verify", "--claim", "nope.json",
                        "--sources", "nope.json"], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": ROOT})
    assert p.returncode == 2 and "error" in p.stderr
