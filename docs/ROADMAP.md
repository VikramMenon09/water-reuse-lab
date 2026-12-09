# Roadmap

## 0.1 — Runnable research slice

- Strict, bounded input documents with explicit hypothetical or user-supplied provenance.
- Exact annual water balances, treatment electricity, incremental operating costs and real discounted cashflows.
- Reproducible JSON/CSV exports, original input bytes and an integrity manifest.
- Independent numerical checks, an installed-command exercise and reviewed documentation of limitations.

## Next useful investigations

1. Add a bounded sensitivity grid for supply prices, recovery and energy intensity, preserving every input and reporting crossings without a preferred-option claim.
2. Model seasonal demand, storage and available treatment capacity only after specifying and independently checking an explicit time-step water balance.
3. Develop one sourced case study with compatible water boundaries, actual tariff billing rules, dated capital/operating estimates and verified redistribution terms. Keep observations distinct from assumptions.
4. Add replacement and residual-value schedules with transparent discounting and tests for differing equipment lives.
5. Build an accessible interface around the same input and report formats, with visible units, provenance and a downloadable calculation record.

These are proposed directions, not supported capabilities. Treatment quality, contaminant behavior and site-specific compliance require a separate, properly sourced model and review before they could become features.
