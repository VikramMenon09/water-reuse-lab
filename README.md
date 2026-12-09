# Water Reuse Lab

Compare process-water reuse options through their freshwater intake, wastewater discharge, added treatment electricity and incremental business costs. Keep every assumption and exact calculation in a reusable research record.

Water Reuse Lab is a Python 3.11+ command-line tool for macOS and Linux, with no runtime dependencies. Its first release models an annual steady-state process and constant-price project cashflows. It preserves a no-reuse baseline alongside every option; it does not select a winner.

## Run the demonstration

From a checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
mkdir -p runs
water-reuse-lab analyze --input examples/hypothetical.json --output runs/example
```

The equivalent module command is `python -m water_reuse_lab analyze --input examples/hypothetical.json --output runs/example`. Choose a new output directory for each run. Existing files or directories are never overwritten, and the output parent must already exist on a filesystem that supports hard links.

The example is **entirely hypothetical**, including treatment performance, electricity, costs and the discount rate. It is a demonstration, not a technology benchmark or a quoted price. Its gross process inlet demand is 100,000 m³/year, and its process consumes 10,000 m³/year in every case:

| Result | No reuse | Moderate capture | Higher capture |
| --- | ---: | ---: | ---: |
| Freshwater intake, m³/year | 100,000 | 66,250 | 31,150 |
| Wastewater discharge, m³/year | 90,000 | 56,250 | 21,150 |
| Added treatment electricity, kWh/year | 0 | 36,000 | 129,600 |
| Operating saving, constant 2026 USD/year | 0 | 37,020 | 66,692 |
| Net present value, constant 2026 USD | 0.00 | 35,858.63 | −35,022.05 |

Net present values use the example's 10-year horizon and 5% real discount rate and are rounded here to two decimal places; the report retains fuller displays and exact fractions. Capital costs and the timing of cashflows also affect the result. Lower freshwater intake alone does not establish a lower-cost or lower-energy project.

## What you receive

Each run produces five files:

- `input.json` — the original input bytes, including source/assumption notes.
- `report.json` — inputs, baseline, options, exact water/cost results and annual discounted cashflows.
- `summary.csv` — a long-form metric ledger with units, decimal displays and exact fractions.
- `cashflows.csv` — the annual incremental cashflow ledger with exact fractions.
- `manifest.json` — file sizes and SHA-256 hashes, input basis, tool version and UTC creation time.

Replay the saved input into a new directory:

```sh
water-reuse-lab analyze --input runs/example/input.json --output runs/replayed
```

The input, report and both CSV files reproduce byte for byte with the same software version. The manifest records the new run time. Hashes detect changed bytes; they do not authenticate the assumptions or their sources.

An interrupted process can leave an incomplete output directory and a hidden sibling directory named `.water-reuse-stage-*` containing exact input copies. After confirming no run is active, inspect and remove any interrupted staging directory and incomplete output you no longer need, then retry with a new output path. Ordinary error cleanup does not guarantee durability through power loss. See [export behavior](docs/FORMAT.md#export-integrity-and-replay) for details.

## Use your own inputs

Copy [the example](examples/hypothetical.json), retain its required fields and read the [input and output format](docs/FORMAT.md). Decimal inputs are quoted fixed-point strings, such as `"0.75"`, to preserve their exact values. The tool rejects missing fields, unknown fields, duplicate JSON keys and out-of-range inputs.

Choose `hypothetical` for invented scenarios, or `user_supplied` for your own estimates. Neither label claims independent verification. Record source identity, units, measurement period, retrieval dates and limitations in `provenance` and the option notes. All costs must share one currency and constant-price basis.

Read the [model and its boundaries](docs/MODEL.md) before interpreting results. It assumes recovered water can serve the intended process and excludes water quality, contaminant accumulation, seasonal storage, start-up demand and regulatory feasibility. Consumptive use is unchanged. Energy means added treatment electricity only; the tool does not calculate net facility energy or emissions. Cashflows exclude replacement, escalation, residual value, financing and taxes.

## Development

```sh
python -m unittest discover -s tests -v
python -I scripts/check_installed.py
```

The installed check requires the package to be installed in the active environment. Tests cover input validation, water conservation, exact financial calculations, independent numerical cases, reproducible exports and failure preservation. See the [roadmap](docs/ROADMAP.md) for proposed next capabilities and [source notes](docs/SOURCES.md) for conceptual references.

Code and original documentation are available under the [MIT License](LICENSE). Development uses AI assistance. [Pull-request descriptions](https://github.com/VikramMenon09/water-reuse-lab/pulls) identify the actual Claude review scope and the numerical and command-line checks run separately.
