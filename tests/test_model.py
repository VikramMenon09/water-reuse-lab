"""Behavioral examples and exact conservation checks for the annual model."""

from copy import deepcopy
from decimal import Inexact, Rounded, ROUND_DOWN, localcontext
from fractions import Fraction
import hashlib
import json
import unittest

from water_reuse_lab import __version__
from water_reuse_lab.model import build_report, quantity
from water_reuse_lab.schema import load_config


def _document():
    return {
        "schema_version": 1,
        "title": "Invented model test",
        "input_basis": "hypothetical",
        "currency": "USD",
        "price_basis": "Constant 2026 USD, invented inputs",
        "provenance": "All values invented to exercise the equations; not observations.",
        "annual_process_demand_m3": "100000",
        "consumptive_fraction": "0.1",
        "water_supply_cost_per_m3": "1.2",
        "wastewater_cost_per_m3": "1.0",
        "electricity_cost_per_kwh": "0.18",
        "real_discount_rate": "0.05",
        "analysis_years": 10,
        "options": [{
            "id": "moderate",
            "label": "Invented reuse option",
            "notes": "No treatment feasibility is implied.",
            "treated_fraction": "0.5",
            "recovery_fraction": "0.75",
            "treatment_kwh_per_m3_feed": "0.8",
            "other_treatment_cost_per_m3_feed": "0.35",
            "fixed_annual_cost": "15000",
            "capital_cost": "250000",
        }],
    }


def _report(document=None):
    raw = json.dumps(document if document is not None else _document()).encode("utf-8")
    return build_report(load_config(raw), hashlib.sha256(raw).hexdigest())


def _exact(quant):
    return Fraction(int(quant["exact"]["numerator"]), int(quant["exact"]["denominator"]))


def _metrics(entry):
    return {name: _exact(quant) for name, quant in entry["metrics"].items()}


class ModelTests(unittest.TestCase):
    def test_worked_example_water_costs_and_discounted_cashflows(self):
        report = _report()
        baseline = _metrics(report["baseline"])
        self.assertEqual(baseline["annual_operating_cost"], 210000)
        result = report["options"][0]
        metrics = _metrics(result)
        expected = {
            "process_demand_m3": 100000,
            "consumptive_use_m3": 10000,
            "process_return_m3": 90000,
            "treatment_feed_m3": 45000,
            "reused_water_m3": 33750,
            "freshwater_intake_m3": 66250,
            "untreated_discharge_m3": 45000,
            "treatment_reject_m3": 11250,
            "wastewater_discharge_m3": 56250,
            "freshwater_reduction_m3": 33750,
            "discharge_reduction_m3": 33750,
            "treatment_electricity_kwh": 36000,
            "water_supply_cost": 79500,
            "wastewater_cost": 56250,
            "treatment_electricity_cost": 6480,
            "other_treatment_cost": 15750,
            "fixed_annual_cost": 15000,
            "annual_operating_cost": 172980,
            "annual_operating_saving": 37020,
            "capital_cost": 250000,
        }
        for key, value in expected.items():
            with self.subTest(metric=key):
                self.assertEqual(metrics[key], value)
        # Annuity closed form is independent of the model's annual ledger sum.
        annuity = (1 - Fraction(20, 21) ** 10) / Fraction(1, 20)
        self.assertEqual(metrics["net_present_value"], -250000 + 37020 * annuity)
        self.assertEqual(len(result["cashflows"]), 11)
        self.assertEqual(_exact(result["cashflows"][0]["net_cashflow"]), -250000)
        self.assertEqual(_exact(result["cashflows"][0]["discount_factor"]), 1)
        self.assertEqual(_exact(result["cashflows"][1]["present_value"]), Fraction(37020 * 20, 21))
        self.assertEqual(_exact(result["cashflows"][10]["discount_factor"]), Fraction(20, 21) ** 10)

    def test_conservation_across_fraction_boundaries(self):
        for loss in ("0", "0.1", "1"):
            for treated in ("0", "0.333333333333", "1"):
                for recovery in ("0", "0.75", "1"):
                    with self.subTest(loss=loss, treated=treated, recovery=recovery):
                        doc = _document()
                        doc["consumptive_fraction"] = loss
                        doc["options"][0]["treated_fraction"] = treated
                        doc["options"][0]["recovery_fraction"] = recovery
                        report = _report(doc)
                        baseline = _metrics(report["baseline"])
                        m = _metrics(report["options"][0])
                        self.assertEqual(m["process_demand_m3"], m["freshwater_intake_m3"] + m["reused_water_m3"])
                        self.assertEqual(m["freshwater_intake_m3"], m["consumptive_use_m3"] + m["wastewater_discharge_m3"])
                        self.assertEqual(m["treatment_feed_m3"], m["reused_water_m3"] + m["treatment_reject_m3"])
                        self.assertEqual(m["wastewater_discharge_m3"], m["untreated_discharge_m3"] + m["treatment_reject_m3"])
                        self.assertEqual(m["consumptive_use_m3"], baseline["consumptive_use_m3"])
                        self.assertEqual(m["freshwater_reduction_m3"], m["discharge_reduction_m3"])
                        for residual in ("process_balance_residual_m3", "external_balance_residual_m3", "treatment_balance_residual_m3"):
                            self.assertEqual(m[residual], 0)
                        for key, value in m.items():
                            if key not in ("annual_operating_saving", "net_present_value"):
                                self.assertGreaterEqual(value, 0)

    def test_full_loop_is_mathematical_endpoint_with_unchanged_consumption(self):
        doc = _document()
        doc["consumptive_fraction"] = "0"
        doc["options"][0].update(treated_fraction="1", recovery_fraction="1")
        report = _report(doc)
        m = _metrics(report["options"][0])
        self.assertEqual(m["freshwater_intake_m3"], 0)
        self.assertEqual(m["wastewater_discharge_m3"], 0)
        self.assertEqual(m["reused_water_m3"], m["process_demand_m3"])
        self.assertTrue(any("does not establish treatment feasibility" in note for note in report["assumptions"]))

    def test_zero_recovery_still_includes_treatment_costs(self):
        doc = _document()
        doc["options"][0]["recovery_fraction"] = "0"
        m = _metrics(_report(doc)["options"][0])
        self.assertEqual(m["freshwater_reduction_m3"], 0)
        self.assertEqual(m["discharge_reduction_m3"], 0)
        self.assertEqual(m["annual_operating_saving"], -37230)
        self.assertLess(m["net_present_value"], -250000)
        self.assertEqual(m["treatment_electricity_kwh"], 36000)

    def test_zero_treatment_keeps_fixed_cost_and_capital(self):
        doc = _document()
        doc["options"][0]["treated_fraction"] = "0"
        m = _metrics(_report(doc)["options"][0])
        self.assertEqual(m["reused_water_m3"], 0)
        self.assertEqual(m["treatment_electricity_kwh"], 0)
        self.assertEqual(m["other_treatment_cost"], 0)
        self.assertEqual(m["annual_operating_saving"], -15000)
        self.assertEqual(m["capital_cost"], 250000)

    def test_all_process_water_consumed_leaves_no_treatment_feed(self):
        doc = _document()
        doc["consumptive_fraction"] = "1"
        m = _metrics(_report(doc)["options"][0])
        self.assertEqual(m["process_return_m3"], 0)
        self.assertEqual(m["treatment_feed_m3"], 0)
        self.assertEqual(m["freshwater_intake_m3"], 100000)
        self.assertEqual(m["consumptive_use_m3"], 100000)
        self.assertEqual(m["wastewater_discharge_m3"], 0)

    def test_zero_discount_uses_exact_horizon_and_year_zero(self):
        for horizon in (1, 10, 50):
            with self.subTest(horizon=horizon):
                doc = _document()
                doc.update(real_discount_rate="0", analysis_years=horizon)
                option = _report(doc)["options"][0]
                self.assertEqual(_metrics(option)["net_present_value"], -250000 + horizon * 37020)
                self.assertEqual([row["year"] for row in option["cashflows"]], list(range(horizon + 1)))
                self.assertTrue(all(_exact(row["discount_factor"]) == 1 for row in option["cashflows"]))

    def test_baseline_incremental_cashflows_and_savings_are_zero(self):
        baseline = _report()["baseline"]
        m = _metrics(baseline)
        for name in ("reused_water_m3", "capital_cost", "fixed_annual_cost", "annual_operating_saving", "net_present_value"):
            self.assertEqual(m[name], 0)
        for row in baseline["cashflows"]:
            self.assertEqual(_exact(row["net_cashflow"]), 0)
            self.assertEqual(_exact(row["present_value"]), 0)

    def test_options_are_independent_and_preserve_input_order(self):
        doc = _document()
        other = deepcopy(doc["options"][0])
        other.update(id="second", treated_fraction="0.9", recovery_fraction="0.85", treatment_kwh_per_m3_feed="1.6", other_treatment_cost_per_m3_feed="0.45", fixed_annual_cost="25000", capital_cost="550000")
        doc["options"].append(other)
        together = _report(doc)
        self.assertEqual([row["id"] for row in together["options"]], ["moderate", "second"])
        self.assertEqual(_metrics(together["options"][1])["annual_operating_saving"], 66692)
        self.assertEqual(_metrics(together["options"][1])["treatment_electricity_kwh"], 129600)
        doc["options"] = [other]
        self.assertEqual(together["options"][1], _report(doc)["options"][0])

    def test_provenance_and_input_tokens_retained_without_aliasing(self):
        doc = _document()
        doc["annual_process_demand_m3"] = "100000.000"
        raw = json.dumps(doc, ensure_ascii=False, indent=3).encode("utf-8")
        config = load_config(raw)
        digest = hashlib.sha256(raw).hexdigest()
        report = build_report(config, digest)
        self.assertEqual(report["inputs"], doc)
        self.assertEqual(report["input_sha256"], digest)
        self.assertEqual(report["tool"], {"name": "water-reuse-lab", "version": __version__})
        self.assertEqual(report["input_basis"], "hypothetical")
        self.assertEqual(report["price_basis"], doc["price_basis"])
        self.assertEqual(report["inputs"]["annual_process_demand_m3"], "100000.000")
        config.original["title"] = "changed later"
        self.assertEqual(report["inputs"]["title"], doc["title"])
        report["inputs"]["options"][0]["notes"] = "report-side change"
        self.assertEqual(config.original["options"][0]["notes"], doc["options"][0]["notes"])

    def test_units_and_quantity_shapes_are_consistent(self):
        report = _report()
        baseline_keys = set(report["baseline"]["metrics"])
        self.assertEqual(len(baseline_keys), 24)
        for entry in [report["baseline"], *report["options"]]:
            self.assertEqual(set(entry["metrics"]), baseline_keys)
            for metric, q in entry["metrics"].items():
                self.assertEqual(set(q), {"unit", "decimal", "exact"})
                self.assertEqual(set(q["exact"]), {"numerator", "denominator"})
                self.assertGreater(int(q["exact"]["denominator"]), 0)
                expected_unit = "m3/year" if metric.endswith("_m3") else "USD/year"
                if metric == "treatment_electricity_kwh":
                    expected_unit = "kWh/year"
                elif metric in ("capital_cost", "net_present_value"):
                    expected_unit = "USD"
                self.assertEqual(q["unit"], expected_unit)
            for row in entry["cashflows"]:
                self.assertEqual(row["net_cashflow"]["unit"], "USD")
                self.assertEqual(row["present_value"]["unit"], "USD")
                self.assertEqual(row["discount_factor"]["unit"], "fraction")

    def test_decimal_context_cannot_change_report_or_raise_rounding_traps(self):
        expected = _report()
        with localcontext() as ctx:
            ctx.prec = 2
            ctx.rounding = ROUND_DOWN
            ctx.Emax = 2
            ctx.Emin = -2
            ctx.capitals = 0
            ctx.clamp = 1
            ctx.traps[Inexact] = True
            ctx.traps[Rounded] = True
            self.assertEqual(_report(), expected)
            self.assertEqual(ctx.prec, 2)
            self.assertEqual(ctx.rounding, ROUND_DOWN)
            self.assertTrue(ctx.traps[Inexact])
            self.assertFalse(ctx.flags[Inexact])

    def test_exact_fraction_and_half_even_decimal_display(self):
        third = quantity(Fraction(1, 3), "fraction")
        self.assertEqual(third["decimal"], "0.3333333333333333333333333333")
        self.assertEqual(third["exact"], {"numerator": "1", "denominator": "3"})
        self.assertEqual(quantity(Fraction(-1, 3), "fraction")["decimal"], "-0.3333333333333333333333333333")
        # At a 29th digit of exactly 5, the retained final digit rounds to even.
        self.assertEqual(quantity(Fraction(10000000000000000000000000005, 10 ** 28), "fraction")["decimal"], "1.000000000000000000000000000")
        self.assertEqual(quantity(Fraction(10000000000000000000000000015, 10 ** 28), "fraction")["decimal"], "1.000000000000000000000000002")

    def test_quantity_rejects_float_or_decimal_substitution(self):
        with self.assertRaises(TypeError):
            quantity(0.1, "fraction")

    def test_tiny_nonzero_values_retain_exactness(self):
        self.assertEqual(quantity(Fraction(1, 10 ** 36), "m3/year")["decimal"], "1E-36")
        doc = _document()
        doc.update(annual_process_demand_m3="0.000000000001", consumptive_fraction="0", real_discount_rate="0.999999999999", analysis_years=50)
        doc["options"][0].update(treated_fraction="0.000000000001", recovery_fraction="0.000000000001")
        report = _report(doc)
        reused = report["options"][0]["metrics"]["reused_water_m3"]
        self.assertEqual(_exact(reused), Fraction(1, 10 ** 36))
        self.assertNotEqual(reused["decimal"], "0")
        self.assertEqual(len(report["options"][0]["cashflows"]), 51)

    def test_maximum_demand_prices_intensities_and_capital_remain_exact(self):
        doc = _document()
        doc.update(
            annual_process_demand_m3="1000000000",
            consumptive_fraction="0",
            water_supply_cost_per_m3="1000000",
            wastewater_cost_per_m3="1000000",
            electricity_cost_per_kwh="1000000",
            real_discount_rate="1",
            analysis_years=50,
        )
        doc["options"][0].update(
            treated_fraction="0.5",
            recovery_fraction="0.5",
            treatment_kwh_per_m3_feed="1000000",
            other_treatment_cost_per_m3_feed="1000000",
            fixed_annual_cost="1000000000000",
            capital_cost="1000000000000",
        )
        report = _report(doc)
        option = report["options"][0]
        m = _metrics(option)
        # Half of 10^9 m3 is treated and half of that returns: 3/4 remains
        # payable at both supply and discharge. Every cost/input bound is used.
        expected = {
            "treatment_feed_m3": 500_000_000,
            "reused_water_m3": 250_000_000,
            "freshwater_intake_m3": 750_000_000,
            "wastewater_discharge_m3": 750_000_000,
            "treatment_electricity_kwh": 500_000_000_000_000,
            "water_supply_cost": 750_000_000_000_000,
            "wastewater_cost": 750_000_000_000_000,
            "treatment_electricity_cost": 500_000_000_000_000_000_000,
            "other_treatment_cost": 500_000_000_000_000,
            "fixed_annual_cost": 1_000_000_000_000,
            "capital_cost": 1_000_000_000_000,
            "annual_operating_cost": 5 * 10 ** 20 + 2 * 10 ** 15 + 10 ** 12,
            "annual_operating_saving": -5 * 10 ** 20 - 10 ** 12,
        }
        for name, value in expected.items():
            with self.subTest(metric=name):
                self.assertEqual(m[name], value)
        self.assertEqual(_metrics(report["baseline"])["annual_operating_cost"], 2 * 10 ** 15)
        # At a 100% rate, the independently summed geometric series is
        # 1/2 + ... + 1/2^50 = 1 - 1/2^50, with capital at year zero.
        expected_npv = -10 ** 12 + (-5 * 10 ** 20 - 10 ** 12) * (1 - Fraction(1, 2 ** 50))
        self.assertEqual(m["net_present_value"], expected_npv)
        self.assertEqual(_exact(option["cashflows"][0]["present_value"]), -10 ** 12)
        self.assertEqual(_exact(option["cashflows"][-1]["discount_factor"]), Fraction(1, 2 ** 50))


if __name__ == "__main__":
    unittest.main()
