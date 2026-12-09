# Sources, assumptions and reuse

The example contains **invented inputs only**. No agency, utility or equipment vendor supplied its quantities, prices, recovery rates, electricity intensities or investment estimates. Sources below support the stated concepts; they are not observations used to calibrate this model. The project has no affiliation with these agencies.

All three primary sources were accessed on **2026-12-09**. Links, dates and the scope actually inspected are retained here so a future update can check the same claims.

| Primary source | Material inspected | Concept used and limits |
| --- | --- | --- |
| U.S. Environmental Protection Agency, [Basic Information about Water Reuse](https://www.epa.gov/waterreuse/basic-information-about-water-reuse), page updated October 1, 2026 | “Basics of Water Reuse Treatment” and “Protecting your health” | Treatment requirements depend on the intended use and exposure. A volume balance alone cannot establish water quality or safe reuse. This tool does not select treatment or assess regulations. |
| U.S. Department of Energy, Federal Energy Management Program, [Best Management Practice #1: Water Management Planning](https://www.energy.gov/cmei/femp/best-management-practice-1-water-management-planning) | Steps 2 and 3: water uses/costs, baseline and water balance | Make the system boundary, water flows and applicable utility prices explicit. Our annual, flat-price model omits the site's seasonal patterns and actual rate structure. No policy requirement or dated executive-order statement on that page is used. |
| Joshua Kneifel and David Webb, NIST, [Handbook 135, 2025 edition](https://doi.org/10.6028/NIST.HB.135e2025), August 2025 | Sections 3.3.5 and 4.2, printed pages 39–43 | Constant-price cashflows pair with a real discount rate. Investment and recurring costs have distinct timing. Our calculation is a limited incremental scenario; it omits replacement, residual value and escalation and does not implement the full FEMP evaluation method. The 2025 edition supersedes the withdrawn 2022 edition. |

No source datasets, PDF pages, photographs or third-party assets are redistributed. This repository contains original code, equations, documentation and a hypothetical example under its [MIT license](../LICENSE); the license does not relicense the linked publications. Links are for attribution and verification. No real tariff, treatment requirement or financial discount rate is recommended.

For a user-supplied analysis, record the original source identity, relevant period, units, geography, retrieval date, reuse terms and assumptions in `provenance` and each option's `notes`. Keep the original source documents separately with permission to use them. The program preserves those statements and the original JSON bytes; it does not authenticate them or turn them into independently verified observations. Each input must use the same currency and constant-price basis.

The bundle's hashes show whether bytes have changed relative to its manifest. Anyone can regenerate a manifest; hashes are not proof of source identity, correct assumptions or a valid engineering design.
