"""Exercise the installed distribution outside the checkout; no test dependencies."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

import water_reuse_lab


ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], cwd: Path, expected: int = 0) -> subprocess.CompletedProcess:
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, timeout=60)
    assert result.returncode == expected, (command, result.returncode, result.stdout, result.stderr)
    assert "Traceback" not in result.stderr, result.stderr
    return result


def verify_manifest(path: Path) -> dict:
    manifest = json.loads((path / "manifest.json").read_bytes())
    assert len(list(path.iterdir())) == 5
    assert set(manifest["files"]) == {"input.json", "report.json", "summary.csv", "cashflows.csv"}
    for name, metadata in manifest["files"].items():
        raw = (path / name).read_bytes()
        assert metadata == {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    assert manifest["input_sha256"] == manifest["files"]["input.json"]["sha256"]
    assert manifest["input_basis"] == "hypothetical"
    return json.loads((path / "report.json").read_bytes())


def main() -> None:
    if sys.flags.optimize:
        raise RuntimeError("Run acceptance checks without -O or -OO; assertions must remain enabled.")
    assert not Path(water_reuse_lab.__file__).resolve().is_relative_to(ROOT / "water_reuse_lab"), "Run against an installed distribution, with python -I."
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert water_reuse_lab.__version__ == version
    console = shutil.which("water-reuse-lab")
    assert console, "The installed console command must be on PATH."
    with tempfile.TemporaryDirectory(prefix="water-reuse-installed-") as temporary:
        root = Path(temporary)
        raw = b" \n" + (ROOT / "examples/hypothetical.json").read_bytes() + b"\n"
        input_path = root / "scenario.json"
        input_path.write_bytes(raw)
        first, replay = root / "first", root / "replay"
        assert run([console, "--version"], root).stdout.strip() == f"water-reuse-lab {version}"
        run([console, "analyze", "--input", str(input_path), "--output", str(first)], root)
        report = verify_manifest(first)
        assert (first / "input.json").read_bytes() == raw
        assert report["input_basis"] == "hypothetical"
        moderate, higher = report["options"]
        expected = [
            (moderate, {"freshwater_intake_m3": "66250", "wastewater_discharge_m3": "56250", "consumptive_use_m3": "10000", "treatment_electricity_kwh": "36000", "annual_operating_saving": "37020"}),
            (higher, {"freshwater_intake_m3": "31150", "wastewater_discharge_m3": "21150", "consumptive_use_m3": "10000", "treatment_electricity_kwh": "129600", "annual_operating_saving": "66692"}),
        ]
        for entry, metrics in expected:
            for name, value in metrics.items():
                assert entry["metrics"][name]["exact"] == {"numerator": value, "denominator": "1"}
            for metric in ("process_balance_residual_m3", "external_balance_residual_m3", "treatment_balance_residual_m3"):
                assert entry["metrics"][metric]["exact"] == {"numerator": "0", "denominator": "1"}
        run([sys.executable, "-I", "-m", "water_reuse_lab", "analyze", "--input", str(first / "input.json"), "--output", str(replay)], root)
        verify_manifest(replay)
        for name in ("input.json", "report.json", "summary.csv", "cashflows.csv"):
            assert (first / name).read_bytes() == (replay / name).read_bytes(), name
        canonical = root / "canonical"
        run([console, "analyze", "--input", str(ROOT / "examples/hypothetical.json"), "--output", str(canonical)], root)
        fixture = json.loads((ROOT / "examples/hypothetical.expected-sha256.json").read_text())
        assert fixture["tool_version"] == version
        for name, digest in fixture["files"].items():
            assert hashlib.sha256((canonical / name).read_bytes()).hexdigest() == digest, name
        before = {p.name: p.read_bytes() for p in first.iterdir()}
        run([console, "analyze", "--input", str(input_path), "--output", str(first)], root, 2)
        assert before == {p.name: p.read_bytes() for p in first.iterdir()}
        invalid = root / "invalid.json"
        invalid.write_text('{"schema_version":NaN}')
        run([console, "analyze", "--input", str(invalid), "--output", str(root / "invalid")], root, 2)
        assert not (root / "invalid").exists()
        # A documented upper-size case exercises every option and full cashflow horizon.
        maximum = json.loads(raw)
        maximum["analysis_years"] = 50
        maximum["real_discount_rate"] = "0.000000000001"
        maximum["annual_process_demand_m3"] = "1000000000"
        maximum["consumptive_fraction"] = "0.123456789012"
        for name in ("water_supply_cost_per_m3", "wastewater_cost_per_m3", "electricity_cost_per_kwh"):
            maximum[name] = "1000000"
        maximum["options"] = [dict(maximum["options"][0], id=f"case_{i}", treated_fraction="0.999999999999", recovery_fraction="0.987654321098", treatment_kwh_per_m3_feed="1000000", other_treatment_cost_per_m3_feed="1000000", fixed_annual_cost="1000000000000", capital_cost="1000000000000") for i in range(8)]
        maximum_input = root / "maximum.json"
        maximum_input.write_text(json.dumps(maximum))
        maximum_output = root / "maximum"
        run([console, "analyze", "--input", str(maximum_input), "--output", str(maximum_output)], root)
        largest = verify_manifest(maximum_output)
        assert len(largest["options"]) == 8
        rows = list(csv.DictReader(io.StringIO((maximum_output / "cashflows.csv").read_text())))
        assert len(rows) == 9 * 51 * 3
        assert all(len(entry["cashflows"]) == 51 for entry in [largest["baseline"], *largest["options"]])
        assert not list(root.glob(".water-reuse-stage-*")), "Staging folders remain after normal completion."
        print("Installed console/module, exact demonstration, canonical hashes, byte replay, manifest, no-overwrite, invalid input and 8-option/50-year maximum-cost acceptance passed.")


if __name__ == "__main__":
    main()
