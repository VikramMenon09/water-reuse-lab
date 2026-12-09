"""Reproducible ledgers and a byte-preserving, non-overwriting export."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from datetime import datetime, timezone

from . import __version__
from .model import build_report
from .schema import MAX_INPUT_BYTES, load_config


class BundleError(ValueError):
    """A bundle could not be safely read or published."""


def read_input(path: Path) -> bytes:
    """Bound reads and refuse special files, including FIFOs and symlinks."""
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise BundleError("input must be a regular file")
            if info.st_size > MAX_INPUT_BYTES:
                raise BundleError("input exceeds 131072 bytes")
            raw = handle.read(MAX_INPUT_BYTES + 1)
    except OSError as exc:
        raise BundleError(f"cannot read input file: {exc.strerror}") from exc
    if len(raw) > MAX_INPUT_BYTES:
        raise BundleError("input exceeds 131072 bytes")
    return raw


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


def _csv_bytes(rows: list[list[object]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _quantity_cells(quantity: dict) -> list[str]:
    return [quantity["unit"], quantity["decimal"], quantity["exact"]["numerator"], quantity["exact"]["denominator"]]


def render_files(raw: bytes) -> tuple[dict, dict[str, bytes]]:
    """Validate and render all deterministic outputs before touching the destination."""
    config = load_config(raw)
    report = build_report(config, hashlib.sha256(raw).hexdigest())
    summaries: list[list[object]] = [["option_id", "metric", "unit", "decimal", "exact_numerator", "exact_denominator"]]
    cashflows: list[list[object]] = [["option_id", "year", "metric", "unit", "decimal", "exact_numerator", "exact_denominator"]]
    for entry in [report["baseline"], *report["options"]]:
        for metric, quantity in entry["metrics"].items():
            summaries.append([entry["id"], metric, *_quantity_cells(quantity)])
        for flow in entry["cashflows"]:
            for metric in ("net_cashflow", "discount_factor", "present_value"):
                cashflows.append([entry["id"], flow["year"], metric, *_quantity_cells(flow[metric])])
    return report, {
        "input.json": raw,
        "report.json": _json_bytes(report),
        "summary.csv": _csv_bytes(summaries),
        "cashflows.csv": _csv_bytes(cashflows),
    }


def write_bundle(raw: bytes, output: Path) -> dict:
    """Write to a new directory only; publish the integrity manifest last.

    Ordinary failures remove only unchanged files this call created. A process
    interruption can leave a partial output and a hidden sibling staging folder
    containing input copies; neither is silently reused. No power-loss durability
    guarantee is made. See docs/FORMAT.md before removing interruption artifacts.
    """
    report, files = render_files(raw)
    output = Path(output)
    parent = output.parent
    try:
        if not parent.is_dir():
            raise BundleError("output parent directory must already exist")
        if os.path.lexists(output):
            raise BundleError("output already exists; choose a new directory")
    except OSError as exc:
        raise BundleError(f"cannot inspect output parent: {exc.strerror or type(exc).__name__}") from exc
    manifest = {
        "schema_version": 1,
        "tool": {"name": "water-reuse-lab", "version": __version__},
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "input_basis": report["input_basis"],
        "input_sha256": report["input_sha256"],
        "integrity_scope": "SHA-256 and byte lengths detect changes; they do not authenticate sources or validate assumptions.",
        "files": {
            name: {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
            for name, content in files.items()
        },
    }
    files["manifest.json"] = _json_bytes(manifest)
    created: dict[str, tuple[int, int, bytes]] = {}
    output_created = False
    output_identity: tuple[int, int] | None = None
    try:
        with tempfile.TemporaryDirectory(prefix=".water-reuse-stage-", dir=parent) as staging_name:
            staging = Path(staging_name)
            for name, content in files.items():
                (staging / name).write_bytes(content)
            # Exclusive directory and file creation also handles a competing writer
            # that creates the destination after the first existence check.
            output.mkdir()
            output_created = True
            info = output.stat(follow_symlinks=False)
            output_identity = (info.st_dev, info.st_ino)
            for name, content in files.items():
                # A hard link adds a complete staged file and refuses any existing
                # target. Sibling staging keeps both paths on the same filesystem.
                os.link(staging / name, output / name)
                info = (staging / name).stat()
                created[name] = (info.st_dev, info.st_ino, content)
    except OSError as exc:
        if output_created:
            _remove_own_files(output, output_identity, created)
        raise BundleError(f"cannot publish bundle: {exc.strerror or type(exc).__name__}") from exc
    return report


def _remove_own_files(output: Path, identity: tuple[int, int] | None, created: dict) -> None:
    """Do not remove a replacement directory or a file changed by another writer."""
    try:
        info = output.stat(follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != identity:
            return
        for name, (device, inode, content) in created.items():
            path = output / name
            try:
                info = path.stat(follow_symlinks=False)
                if stat.S_ISREG(info.st_mode) and (info.st_dev, info.st_ino) == (device, inode) and path.read_bytes() == content:
                    path.unlink()
            except OSError:
                pass
        try:
            output.rmdir()  # Only succeeds when no unknown or changed file remains.
        except OSError:
            pass
    except OSError:
        pass
