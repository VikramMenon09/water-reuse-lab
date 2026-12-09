# Model and interpretation

Water Reuse Lab compares an existing process with user-defined reuse options. It is an annual steady-state accounting model, with exact arithmetic for supplied decimal inputs. The demonstration is invented. A calculation does not verify its inputs or establish whether a treatment system can be built or operated safely.

## Water boundary

The same gross process inlet demand applies to the baseline and every option. This demand includes both freshwater and water recirculated from the process. There is no imported reclaimed-water supply.

Let:

| Symbol | Input or flow | Unit |
| --- | --- | --- |
| `D` | Gross process inlet demand | m³/year |
| `f` | Fraction consumed or irrecoverably lost by the process | fraction of `D` |
| `s` | Fraction of the process return sent to treatment | fraction of return |
| `r` | Fraction of treatment feed recovered for reuse | fraction of feed |

The process consumes `C = D × f` and returns `E = D × (1 − f)`. Treatment receives `T = E × s`, recovers `R = T × r`, and discharges the remaining `T − R`. The untreated portion of the process return is `E − T`. Every recovered unit substitutes for one unit of freshwater at the same process inlet.

Freshwater intake is `M = D − R`. Total wastewater discharge is `W = E − R`, comprising untreated return plus treatment reject. The report exposes three exact conservation residuals:

```text
Process inlet:       D − M − R = 0
External boundary:   M − C − W = 0
Treatment boundary:  T − R − reject = 0
```

The baseline has no treatment or reuse: freshwater intake is `D`, and wastewater discharge is `E`. Under this model, freshwater intake and wastewater discharge both decline by `R`. **Consumptive use remains `C` in every option.** A reduction in freshwater intake is not a reduction in consumptive use.

All volumes are annual flows. The model assumes no water loss in treatment apart from liquid reject, no accumulation, and complete usability of recovered water for the intended process. It excludes start-up filling, storage, seasonal timing, capacity limits, treatment quality, salt or contaminant accumulation, minimum blowdown, and regulatory requirements. For example, zero process loss combined with complete capture and recovery mathematically gives zero freshwater intake at steady state. That endpoint does not establish a feasible closed-loop system.

## Costs and treatment electricity

The same flat marginal unit prices apply to the baseline and each option. Prices are user inputs; the example contains no real utility tariff. Wastewater charges apply to modeled discharge, which may differ from the billing basis of a real utility. Fixed water-service charges, blocks, demand charges, strength-based wastewater surcharges, rebates and taxes are excluded.

The baseline annual operating cost includes freshwater supply and wastewater discharge only:

```text
baseline cost = D × supply price + E × wastewater price
```

For each option:

```text
treatment electricity = T × electricity per m³ of feed
treatment electricity cost = treatment electricity × electricity price
other treatment cost = T × other treatment cost per m³ of feed
annual operating cost = M × supply price + W × wastewater price
                      + treatment electricity cost + other treatment cost
                      + fixed annual treatment cost
annual operating saving = baseline cost − option annual operating cost
```

Feed-based intensities apply to `T`, including water subsequently rejected. They do not apply only to recovered product `R`. Treatment electricity is **added treatment electricity**, not a change in total facility energy use. The model has no upstream supply/disposal energy factors, displaced process energy, greenhouse-gas factors or life-cycle emissions assessment.

All monetary inputs use one declared currency and one constant-price basis. The currency field is a three-letter label, not a currency conversion or validation service. Common process costs are outside the comparison. A negative saving is retained as an added annual cost. The software neither ranks options nor recommends a purchase.

## Incremental cashflows

Capital cost is an incremental outflow at year 0. Constant annual operating savings arrive at the end of years 1 through `H`. The real discount rate `d` is a fraction, so `"0.05"` means 5%, and is applied to constant-price cashflows:

```text
cashflow at year 0 = −capital cost
cashflow at year t = annual operating saving, for t = 1 … H
discount factor at year t = 1 / (1 + d)^t
present value at year t = cashflow × discount factor
net present value = sum of present values from year 0 through H
```

When `d = 0`, net present value is `−capital + H × annual saving`. The report includes every annual cashflow, factor and present value, including the baseline's zero incremental cashflows. It assumes no inflation, real price escalation, degradation, replacement, salvage value, residual value, financing, depreciation or taxes. A common horizon does not guarantee equal real equipment lives. Users must establish a compatible analysis boundary before interpreting an actual project comparison.

## Exactness and provenance

The parser converts fixed-point decimal strings to rational numbers. Physical quantities, costs and every discounted cashflow remain exact rational values in the report. Decimal displays use 28 significant digits and round half to even; they may be rounded, and exact numerator/denominator strings are authoritative. Fraction exactness expresses the arithmetic of the inputs, not the measurement precision or reliability of a real-world estimate.

Every report retains the complete parsed input, original decimal tokens, input basis, currency, price basis, provenance statement and per-option notes. The bundle also retains the exact original input bytes. Hashes support file-integrity checks, not source authentication. `user_supplied` means supplied by the person creating the input; it does not mean externally verified or observed. Use the provenance field and option notes to identify measurement periods, units, source identity and retrieval dates for actual estimates.

## Conceptual references

The equations above define this project's simplified model. The following sources motivate its accounting and interpretation; they do not supply the example numbers, validate treatment assumptions, or endorse this software:

- [US EPA, Basic Information about Water Reuse](https://www.epa.gov/waterreuse/basic-information-about-water-reuse): reuse must be considered in relation to the source water and intended use.
- [US Department of Energy FEMP, Best Management Practice #1: Water Management Planning](https://www.energy.gov/cmei/femp/best-management-practice-1-water-management-planning): establish baseline water use and costs, understand the applicable utility rate structure, and prepare a facility water balance.
- [NIST Handbook 135, 2025 edition](https://doi.org/10.6028/NIST.HB.135e2025): life-cycle cost concepts, including consistent real discount rates and constant-dollar cashflows. This implementation uses a deliberately smaller cashflow model; it does not implement the full federal methodology or official discount-rate requirements.

Source access and reuse details are recorded in [SOURCES.md](SOURCES.md). No external dataset or numerical treatment benchmark is bundled.
