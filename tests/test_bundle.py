import contextlib
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from water_reuse_lab.bundle import BundleError, read_input, render_files, write_bundle
from water_reuse_lab.cli import main
from water_reuse_lab.schema import InputError


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "hypothetical.json"


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.raw = EXAMPLE.read_bytes()

    def tearDown(self):
        self.temp.cleanup()

    def test_original_bytes_manifest_and_replay(self):
        # Different whitespace is part of the input identity and remains intact.
        raw = b" \n" + self.raw + b"\n  "
        output = self.root / "first"
        report = write_bundle(raw, output)
        self.assertEqual((output / "input.json").read_bytes(), raw)
        self.assertEqual(report["input_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(report["inputs"], json.loads(raw))
        manifest = json.loads((output / "manifest.json").read_bytes())
        self.assertTrue(manifest["created_at"].endswith("Z"))
        self.assertEqual(set(manifest["files"]), {"input.json", "report.json", "summary.csv", "cashflows.csv"})
        for name, entry in manifest["files"].items():
            data = (output / name).read_bytes()
            self.assertEqual(entry, {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        replay = self.root / "replay"
        self.assertEqual(write_bundle((output / "input.json").read_bytes(), replay), report)
        for name in manifest["files"]:
            self.assertEqual((output / name).read_bytes(), (replay / name).read_bytes())

    def test_csv_contains_all_exact_metrics_and_cashflows(self):
        report, files = render_files(self.raw)
        summary = list(csv.DictReader(io.StringIO(files["summary.csv"].decode())))
        cashflows = list(csv.DictReader(io.StringIO(files["cashflows.csv"].decode())))
        entries = [report["baseline"], *report["options"]]
        self.assertEqual(len(summary), sum(len(entry["metrics"]) for entry in entries))
        self.assertEqual(len(cashflows), len(entries) * 11 * 3)
        indexed = {(row["option_id"], row["metric"]): row for row in summary}
        for entry in entries:
            for metric, q in entry["metrics"].items():
                self.assertEqual(indexed[(entry["id"], metric)], {
                    "option_id": entry["id"], "metric": metric, "unit": q["unit"],
                    "decimal": q["decimal"], "exact_numerator": q["exact"]["numerator"],
                    "exact_denominator": q["exact"]["denominator"],
                })
        self.assertNotIn(b"Hypothetical", files["summary.csv"])

    def test_freeform_spreadsheet_formulas_are_not_exported_to_csv(self):
        value = json.loads(self.raw)
        value["title"] = '=HYPERLINK("https://example.invalid")'
        value["provenance"] = "+1+1"
        value["options"][0]["label"] = "@SUM(1,2)"
        report, files = render_files(json.dumps(value).encode())
        self.assertEqual(report["inputs"]["title"], value["title"])
        for filename in ("summary.csv", "cashflows.csv"):
            self.assertNotIn(b"HYPERLINK", files[filename])
            self.assertNotIn(b"@SUM", files[filename])

    def test_existing_directory_file_and_symlinks_preserved(self):
        directory = self.root / "existing"
        directory.mkdir()
        (directory / "report.json").write_bytes(b"user work")
        regular = self.root / "file"
        regular.write_bytes(b"user file")
        symlink = self.root / "link"
        symlink.symlink_to(directory)
        dangling = self.root / "dangling"
        dangling.symlink_to(self.root / "absent")
        for path in (directory, regular, symlink, dangling):
            with self.subTest(path=path), self.assertRaises(BundleError):
                write_bundle(self.raw, path)
        self.assertEqual((directory / "report.json").read_bytes(), b"user work")
        self.assertEqual(regular.read_bytes(), b"user file")
        self.assertTrue(dangling.is_symlink())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["dangling", "existing", "file", "link"])

    def test_empty_destination_is_also_preserved(self):
        output = self.root / "empty"
        output.mkdir()
        with self.assertRaises(BundleError):
            write_bundle(self.raw, output)
        self.assertEqual(list(output.iterdir()), [])

    def test_missing_parent_is_not_created(self):
        with self.assertRaises(BundleError):
            write_bundle(self.raw, self.root / "absent" / "out")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_parent_permission_error_is_clean_and_creates_nothing(self):
        stderr = io.StringIO()
        with patch.object(Path, "is_dir", side_effect=PermissionError(13, "Permission denied")):
            with contextlib.redirect_stderr(stderr):
                code = main(["analyze", "--input", str(EXAMPLE), "--output", str(self.root / "blocked")])
        self.assertEqual(code, 2)
        self.assertIn("Permission denied", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_success_removes_staging_directories(self):
        output = self.root / "complete"
        write_bundle(self.raw, output)
        self.assertEqual(list(self.root.iterdir()), [output])

    def test_canonical_example_matches_checked_in_hashes(self):
        _, files = render_files(self.raw)
        fixture = json.loads((EXAMPLE.parent / "hypothetical.expected-sha256.json").read_text())
        self.assertEqual(set(fixture["files"]), set(files))
        for name, digest in fixture["files"].items():
            self.assertEqual(hashlib.sha256(files[name]).hexdigest(), digest, name)

    def test_invalid_input_never_creates_output(self):
        with self.assertRaises(InputError):
            write_bundle(b'{"schema_version":1}', self.root / "invalid")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_competing_directory_writer_is_preserved(self):
        output = self.root / "race"
        original = Path.mkdir

        def race(path, *args, **kwargs):
            if path == output:
                original(path)
                (path / "user.txt").write_bytes(b"another writer")
            return original(path, *args, **kwargs)

        with patch.object(Path, "mkdir", race), self.assertRaises(BundleError):
            write_bundle(self.raw, output)
        self.assertEqual((output / "user.txt").read_bytes(), b"another writer")
        self.assertEqual(list(output.iterdir()), [output / "user.txt"])

    def test_mid_publication_failure_cleans_unchanged_owned_files(self):
        output = self.root / "failure"
        original = os.link

        def fail(source, destination, *args, **kwargs):
            if Path(destination).name == "summary.csv":
                raise OSError(28, "No space left on device")
            return original(source, destination, *args, **kwargs)

        with patch("water_reuse_lab.bundle.os.link", fail), self.assertRaises(BundleError):
            write_bundle(self.raw, output)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rollback_preserves_concurrently_changed_files(self):
        output = self.root / "changed"
        original = os.link

        def fail(source, destination, *args, **kwargs):
            if Path(destination).name == "summary.csv":
                (output / "report.json").write_bytes(b"concurrent user change")
                (output / "other.txt").write_bytes(b"unrelated")
                raise OSError(28, "No space left on device")
            return original(source, destination, *args, **kwargs)

        with patch("water_reuse_lab.bundle.os.link", fail), self.assertRaises(BundleError):
            write_bundle(self.raw, output)
        self.assertEqual((output / "report.json").read_bytes(), b"concurrent user change")
        self.assertEqual((output / "other.txt").read_bytes(), b"unrelated")
        self.assertFalse((output / "input.json").exists())
        self.assertFalse((output / "manifest.json").exists())

    def test_read_rejects_missing_large_and_special_files(self):
        with self.assertRaises(BundleError):
            read_input(self.root / "absent")
        with self.assertRaises(BundleError):
            read_input(self.root)
        large = self.root / "large"
        large.write_bytes(b" " * 131073)
        with self.assertRaises(BundleError):
            read_input(large)
        linked = self.root / "linked"
        linked.symlink_to(EXAMPLE)
        with self.assertRaises(BundleError):
            read_input(linked)
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        with self.assertRaises(BundleError):
            read_input(fifo)
        self.assertEqual(read_input(EXAMPLE), self.raw)

    def test_command_success_and_expected_error(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        output = self.root / "cli"
        args = ["analyze", "--input", str(EXAMPLE), "--output", str(output)]
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 2)
        self.assertIn("hypothetical", stdout.getvalue())
        self.assertIn("37020", stdout.getvalue())
        self.assertIn("added treatment electricity 36000 kWh/year", stdout.getvalue())
        self.assertIn("output already exists", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
