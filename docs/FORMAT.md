# Input and output format, version 1

The complete starting document is [examples/hypothetical.json](../examples/hypothetical.json). Every listed field is required. Unknown or duplicate keys are rejected, including duplicate keys in option objects. Input must be UTF-8 JSON without a byte-order mark and must not exceed 131,072 bytes.

## Scalar conventions

Decimal quantities are strings of unsigned fixed-point digits, optionally followed by a decimal point and 1–12 fractional digits. Examples are `"0"`, `"0.05"` and `"100000.00"`. Signs, exponents, numeric JSON values, `null`, nonfinite values and empty strings are invalid. Decimal strings are at most 64 characters. The parser stores values exactly as fractions and retains the original input tokens.

`schema_version` and `analysis_years` are JSON integers, not booleans. All text must be nonempty printable text within the stated bounds. Free-form text is retained in the JSON files; it is not copied into spreadsheet cells or executed.

## Top-level fields

| Field | Type and constraint | Meaning |
| --- | --- | --- |
| `schema_version` | integer `1` | Input format version |
| `title` | text, up to 200 characters | Scenario label |
| `input_basis` | `"hypothetical"` or `"user_supplied"` | Declared origin; neither is authenticated by the tool |
| `currency` | three uppercase ASCII letters | Shared currency label; no conversion or ISO-currency validation |
| `price_basis` | text, up to 300 characters | Declare a constant-price year and currency |
| `provenance` | text, up to 4,000 characters | Sources, dates, units, coverage and assumptions for the supplied scenario |
| `annual_process_demand_m3` | decimal, greater than 0 and at most 1,000,000,000 | Gross annual process inlet, including reused water |
| `consumptive_fraction` | decimal, 0–1 | Process consumption/irrecoverable loss divided by gross inlet |
| `water_supply_cost_per_m3` | decimal, 0–1,000,000 | Marginal price of external freshwater |
| `wastewater_cost_per_m3` | decimal, 0–1,000,000 | Marginal price of modeled wastewater discharge |
| `electricity_cost_per_kwh` | decimal, 0–1,000,000 | Electricity price for added treatment |
| `real_discount_rate` | decimal, 0–1 | Annual real discount fraction; `"0.05"` is 5% |
| `analysis_years` | integer, 1–50 | Constant annual operating periods after year-0 capital outlay |
| `options` | array, 1–8 objects | Reuse alternatives; the tool adds the no-reuse baseline |

The parser validates the shape and bounds of `price_basis` and `provenance`, not the truth or internal consistency of their contents. Users remain responsible for matching monetary inputs to the declared basis.

## Option fields

| Field | Type and constraint | Meaning |
| --- | --- | --- |
| `id` | unique text matching `[a-z][a-z0-9_-]{0,47}` | Stable identifier; `baseline` is reserved |
| `label` | text, up to 200 characters | Human-readable name |
| `notes` | text, up to 2,000 characters | Option-specific sources and assumptions |
| `treated_fraction` | decimal, 0–1 | Fraction of process return sent to treatment |
| `recovery_fraction` | decimal, 0–1 | Fraction of treatment feed recovered for reuse |
| `treatment_kwh_per_m3_feed` | decimal, 0–1,000,000 | Treatment electricity per m³ fed, including rejected feed |
| `other_treatment_cost_per_m3_feed` | decimal, 0–1,000,000 | Other variable treatment cost per m³ fed |
| `fixed_annual_cost` | decimal, 0–1,000,000,000,000 | Incremental annual fixed treatment cost |
| `capital_cost` | decimal, 0–1,000,000,000,000 | Incremental year-0 capital outlay |

Bounds limit the supported input domain; they are not plausible engineering or economic ranges. Zero recovery still incurs treatment costs when feed and intensities are positive. Fixed cost and capital remain supplied costs even if there is no treated flow.

## Report quantities

`report.json` identifies the software and format version, records the input SHA-256, and retains the complete parsed input in `inputs`. It includes a `baseline` entry and an `options` array. Every entry has the same metric keys and a cashflow for each year from 0 through the horizon.

Each calculated quantity contains its unit, a display string and an exact rational value, for example:

```json
{
  "unit": "m3/year",
  "decimal": "33750",
  "exact": {"numerator": "33750", "denominator": "1"}
}
```

Decimal displays use 28 significant digits with round-half-to-even and may use scientific notation, such as `"1E-36"`. This is an output convention; input decimals still require fixed-point strings. Numerators and denominators are integer strings, and denominators are positive. Exact fractions are authoritative, including when a display is rounded. Outputs can be negative for operating savings, cashflows and net present value; nonnegative input constraints do not remove losses from the results.

Physical flows use `m3/year`; treatment electricity uses `kWh/year`; annual costs and savings use `<currency>/year`; capital cost, net present value and cashflows use `<currency>`; discount factors use `fraction`. Three water-balance residual metrics should be exactly zero. [MODEL.md](MODEL.md) defines every flow and financial boundary.

## Export integrity and replay

The output folder contains the original input bytes, the deterministic report and two deterministic CSV ledgers, plus a manifest with actual UTC creation time and per-file hashes/sizes. CSVs use safe option IDs and fixed metric names rather than free-form labels or notes. They preserve both readable decimal displays and exact fraction components; spreadsheet software may nevertheless reinterpret long numeric cells, so use JSON or a CSV parser for exact downstream analysis.

Replay uses the saved `input.json` as a normal input to the same tool version and a new output path. Derived report and CSV bytes should agree; the creation timestamp in `manifest.json` changes. Hash matching checks file integrity, not source authenticity, engineering suitability or correctness of an untrusted replacement manifest. There is no separate bundle-verification command in version 0.1.

The supported platforms are macOS and Linux. The output parent must already exist on a filesystem that supports hard links; complete staged files are linked into a newly created destination. The final input path component must be an ordinary file, not a symlink or special file; symlinked parent directories may be followed. An existing output path is refused.

The manifest is written last. Ordinary caught failures remove unchanged files created by that run, while preserving unknown or changed files. An abruptly killed process can leave an incomplete output directory and a hidden sibling directory named `.water-reuse-stage-*`. The staging directory can contain an exact copy of the original input, including its provenance text, as well as derived files. After confirming no run is active, inspect these interrupted directories and remove them if no longer needed. Do not remove staging directories belonging to an active run. Incomplete output directories are never reused automatically; choose a new output path for a retry.

This cleanup behavior does not provide a power-loss durability guarantee. Files and directory entries are not explicitly synchronized to durable storage, and the five-file export is not an atomic filesystem transaction. Preserve sensitive input copies and backups according to your own storage requirements.

## Development fixture

[hypothetical.expected-sha256.json](../examples/hypothetical.expected-sha256.json) records the four deterministic example-file hashes for cross-interpreter and cross-platform checks. Review any mismatch; regenerate the fixture only for an intentional example or export-format change, including version metadata, after reviewing the changed outputs. Matching these generated hashes checks reproducibility, not independent validation of the numerical model.
