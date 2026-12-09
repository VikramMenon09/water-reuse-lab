"""The installed and module command-line entry point."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import __version__
from .bundle import BundleError, read_input, write_bundle
from .schema import InputError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="water-reuse-lab",
        description="Compare explicit process-water reuse, added treatment electricity and incremental costs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    analyze = commands.add_parser("analyze", help="write a reproducible scenario bundle to a new directory")
    analyze.add_argument("--input", type=Path, required=True, help="UTF-8 scenario JSON, up to 128 KiB")
    analyze.add_argument("--output", type=Path, required=True, help="new directory under an existing parent")
    args = parser.parse_args(argv)
    try:
        raw = read_input(args.input)
        report = write_bundle(raw, args.output)
    except (BundleError, InputError) as exc:
        # repr prevents even an invalid input's field names from injecting terminal controls.
        print(f"water-reuse-lab: {str(exc)!r}", file=sys.stderr)
        return 2
    print(f"Created 5 files in {str(args.output)!r} ({report['input_basis']}).")
    for entry in report["options"]:
        metrics = entry["metrics"]
        water = metrics["freshwater_reduction_m3"]["decimal"]
        electricity = metrics["treatment_electricity_kwh"]["decimal"]
        saving = metrics["annual_operating_saving"]["decimal"]
        npv = metrics["net_present_value"]["decimal"]
        print(f"{entry['id']}: freshwater reduction {water} m3/year; added treatment electricity {electricity} kWh/year; annual saving {saving} {report['currency']}/year; NPV {npv} {report['currency']}.")
    print("Assumption-based scenarios; consumptive use is unchanged and treatment electricity is not net site energy. See report.json for scope and exact values.")
    return 0
