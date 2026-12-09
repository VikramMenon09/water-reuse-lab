"""Exact steady-state scenario arithmetic; quantities retain authoritative fractions."""

from __future__ import annotations

from copy import deepcopy
from decimal import Context, Decimal, DivisionByZero, InvalidOperation, Overflow
from decimal import ROUND_HALF_EVEN, localcontext
from fractions import Fraction

from . import __version__
from .schema import Option, Scenario


_ZERO = Fraction(0)
_ONE = Fraction(1)


def quantity(value: Fraction, unit: str) -> dict:
    """Render an exact fraction without depending on the caller's Decimal context.

    ``decimal`` is a 28-significant-digit convenience display. The reduced
    numerator and positive denominator in ``exact`` are the authoritative value.
    Scientific notation may appear for very small or large displayed values.
    """
    if not isinstance(value, Fraction):
        raise TypeError("quantity requires a Fraction")
    context = Context(
        prec=28,
        rounding=ROUND_HALF_EVEN,
        Emin=-999999,
        Emax=999999,
        capitals=1,
        clamp=0,
        flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )
    with localcontext(context):
        display = str(Decimal(value.numerator) / Decimal(value.denominator))
    return {
        "unit": unit,
        "decimal": display,
        "exact": {
            "numerator": str(value.numerator),
            "denominator": str(value.denominator),
        },
    }


def _entry(config: Scenario, option: Option | None) -> dict:
    demand = config.annual_process_demand_m3
    consumed = demand * config.consumptive_fraction
    returned = demand - consumed
    feed = returned * option.treated_fraction if option else _ZERO
    reused = feed * option.recovery_fraction if option else _ZERO
    fresh = demand - reused
    untreated = returned - feed
    rejected = feed - reused
    discharged = untreated + rejected
    electricity = feed * option.treatment_kwh_per_m3_feed if option else _ZERO

    supply_cost = fresh * config.water_supply_cost_per_m3
    wastewater_cost = discharged * config.wastewater_cost_per_m3
    electricity_cost = electricity * config.electricity_cost_per_kwh
    other_treatment_cost = feed * option.other_treatment_cost_per_m3_feed if option else _ZERO
    fixed_cost = option.fixed_annual_cost if option else _ZERO
    capital = option.capital_cost if option else _ZERO
    annual_cost = supply_cost + wastewater_cost + electricity_cost + other_treatment_cost + fixed_cost
    baseline_cost = demand * config.water_supply_cost_per_m3 + returned * config.wastewater_cost_per_m3
    annual_saving = baseline_cost - annual_cost

    cashflows = []
    net_present_value = _ZERO
    for year in range(config.analysis_years + 1):
        cashflow = -capital if year == 0 else annual_saving
        factor = _ONE / (_ONE + config.real_discount_rate) ** year
        present_value = cashflow * factor
        net_present_value += present_value
        cashflows.append({
            "year": year,
            "net_cashflow": quantity(cashflow, config.currency),
            "present_value": quantity(present_value, config.currency),
            "discount_factor": quantity(factor, "fraction"),
        })

    physical = {
        "process_demand_m3": demand,
        "consumptive_use_m3": consumed,
        "process_return_m3": returned,
        "treatment_feed_m3": feed,
        "reused_water_m3": reused,
        "freshwater_intake_m3": fresh,
        "untreated_discharge_m3": untreated,
        "treatment_reject_m3": rejected,
        "wastewater_discharge_m3": discharged,
        "freshwater_reduction_m3": demand - fresh,
        "discharge_reduction_m3": returned - discharged,
    }
    annual_costs = {
        "water_supply_cost": supply_cost,
        "wastewater_cost": wastewater_cost,
        "treatment_electricity_cost": electricity_cost,
        "other_treatment_cost": other_treatment_cost,
        "fixed_annual_cost": fixed_cost,
        "annual_operating_cost": annual_cost,
        "annual_operating_saving": annual_saving,
    }
    metrics = {name: quantity(value, "m3/year") for name, value in physical.items()}
    metrics["treatment_electricity_kwh"] = quantity(electricity, "kWh/year")
    metrics.update({
        name: quantity(value, f"{config.currency}/year")
        for name, value in annual_costs.items()
    })
    metrics["capital_cost"] = quantity(capital, config.currency)
    metrics["net_present_value"] = quantity(net_present_value, config.currency)
    metrics.update({
        "process_balance_residual_m3": quantity(demand - fresh - reused, "m3/year"),
        "external_balance_residual_m3": quantity(fresh - consumed - discharged, "m3/year"),
        "treatment_balance_residual_m3": quantity(feed - reused - rejected, "m3/year"),
    })
    return {
        "id": option.id if option else "baseline",
        "label": option.label if option else "No reuse",
        "notes": option.notes if option else (
            "All process inlet demand is supplied by fresh water; process return is discharged. "
            "No added reuse treatment, capital cost or incremental cashflow."
        ),
        "metrics": metrics,
        "cashflows": cashflows,
    }


def build_report(config: Scenario, input_sha256: str) -> dict:
    """Build a deterministic report from a scenario accepted by ``load_config``.

    The supplied hash identifies the original input bytes. It establishes no
    source authenticity or correctness of the user's assumptions.
    """
    return {
        "schema_version": 1,
        "tool": {"name": "water-reuse-lab", "version": __version__},
        "title": config.title,
        "input_basis": config.input_basis,
        "currency": config.currency,
        "price_basis": config.price_basis,
        "analysis_years": config.analysis_years,
        "input_sha256": input_sha256,
        "inputs": deepcopy(config.original),
        "display_precision": {
            "significant_digits": 28,
            "rounding": "ROUND_HALF_EVEN",
            "authoritative": "exact",
        },
        "assumptions": [
            "Annual steady state; gross process inlet demand includes reused water.",
            "Process consumptive use is fixed across options; less fresh intake does not mean less consumptive use.",
            "All recovered product replaces fresh intake, and all untreated return and liquid treatment rejects are discharged.",
            "No treatment water losses, startup fill, storage, seasonality, capacity limits, water-quality constraints, salt buildup or minimum blowdown are modeled.",
            "Recovered water is assumed fit for the process; a mathematical full-reuse endpoint does not establish treatment feasibility or regulatory compliance.",
            "Treatment electricity is added treatment demand only, not net site energy or emissions; no avoided supply or disposal energy is calculated.",
            "Water, wastewater and electricity use flat per-unit prices. Treatment variable costs are per cubic metre of treatment feed.",
            "All monetary inputs use the stated common currency and constant-price basis. A real discount rate is applied to end-of-year savings; capital is paid at year zero.",
            "Baseline operating costs include only supply and discharge. Unchanged process costs are outside the incremental comparison.",
            "No escalation, replacement, degradation, residual value, financing or taxes are modeled; options are comparisons, not recommendations.",
            "Input basis and provenance are supplied statements, not authenticated observations. Exact fractions are authoritative; decimal displays are rounded.",
        ],
        "baseline": _entry(config, None),
        "options": [_entry(config, option) for option in config.options],
    }
