"""Independent identities across 240 bounded rational scenario combinations.

Expected savings are derived from the avoided joint water/discharge bill minus
feed-based treatment cost, rather than subtracting the implementation's total
costs. NPV uses the closed geometric-series form rather than its annual sum.
"""

from fractions import Fraction
import hashlib
import itertools
import json
import unittest

from water_reuse_lab.model import build_report
from water_reuse_lab.schema import load_config


F = Fraction


def exact(quantity):
    return F(int(quantity["exact"]["numerator"]), int(quantity["exact"]["denominator"]))


class IndependentOracleTests(unittest.TestCase):
    def test_240_water_and_cashflow_identities(self):
        combinations = itertools.product(
            ["0", "0.1", "0.5", "0.999999999999", "1"],
            ["0", "0.25", "0.9", "1"],
            ["0", "0.5", "0.85", "1"],
            ["0", "0.000000000001", "1"],
        )
        checked = negative_savings = positive_savings = 0
        for index, (consumption, capture, recovery, rate) in enumerate(combinations):
            demand_token = ["0.000000000001", "12345.678901234567", "1000000000"][index % 3]
            years = [1, 7, 50][(index // 3) % 3]
            fixed = str((index % 5) * 137)
            capital = str((index % 7) * 12345)
            document = {
                "schema_version": 1,
                "title": "Invented exact oracle case",
                "input_basis": "hypothetical",
                "currency": "USD",
                "price_basis": "Constant 2026 USD, invented test inputs",
                "provenance": "Synthetic test combinations, not observations or engineering benchmarks.",
                "annual_process_demand_m3": demand_token,
                "consumptive_fraction": consumption,
                "water_supply_cost_per_m3": "7.25",
                "wastewater_cost_per_m3": "2.50",
                "electricity_cost_per_kwh": "0.19",
                "real_discount_rate": rate,
                "analysis_years": years,
                "options": [{
                    "id": f"case_{index}",
                    "label": "Invented case",
                    "notes": "Synthetic quantities; no treatment feasibility implied.",
                    "treated_fraction": capture,
                    "recovery_fraction": recovery,
                    "treatment_kwh_per_m3_feed": "1.875",
                    "other_treatment_cost_per_m3_feed": "0.0125",
                    "fixed_annual_cost": fixed,
                    "capital_cost": capital,
                }],
            }
            raw = json.dumps(document).encode()
            report = build_report(load_config(raw), hashlib.sha256(raw).hexdigest())
            metrics = report["options"][0]["metrics"]
            baseline = report["baseline"]["metrics"]
            demand, loss, treated, recovered = map(F, (demand_token, consumption, capture, recovery))
            return_fraction = 1 - loss
            substitute_fraction = return_fraction * treated * recovered
            fresh = demand * (1 - substitute_fraction)
            discharged = demand * return_fraction * (1 - treated * recovered)
            avoided = demand * substitute_fraction
            treatment_feed = demand * return_fraction * treated
            consumption_from_boundary = fresh - discharged
            treatment_cost = treatment_feed * (F("1.875") * F("0.19") + F("0.0125")) + F(fixed)
            saving = avoided * F("9.75") - treatment_cost
            discount = 1 / (1 + F(rate))
            annuity = F(years) if discount == 1 else discount * (1 - discount**years) / (1 - discount)
            present_value = saving * annuity - F(capital)
            expected = {
                "freshwater_intake_m3": fresh,
                "wastewater_discharge_m3": discharged,
                "consumptive_use_m3": consumption_from_boundary,
                "freshwater_reduction_m3": avoided,
                "discharge_reduction_m3": avoided,
                "reused_water_m3": avoided,
                "treatment_feed_m3": treatment_feed,
                "treatment_reject_m3": treatment_feed * (1 - recovered),
                "untreated_discharge_m3": demand * return_fraction * (1 - treated),
                "treatment_electricity_kwh": treatment_feed * F("1.875"),
                "annual_operating_saving": saving,
                "net_present_value": present_value,
                "process_balance_residual_m3": F(0),
                "external_balance_residual_m3": F(0),
                "treatment_balance_residual_m3": F(0),
            }
            with self.subTest(index=index, f=consumption, s=capture, r=recovery, discount=rate):
                for name, value in expected.items():
                    self.assertEqual(exact(metrics[name]), value, name)
                    self.assertEqual(metrics[name]["exact"], {
                        "numerator": str(value.numerator),
                        "denominator": str(value.denominator),
                    })
                self.assertEqual(consumption_from_boundary, demand * loss)
                self.assertEqual(exact(baseline["freshwater_intake_m3"]), demand)
                self.assertEqual(exact(baseline["wastewater_discharge_m3"]), demand * return_fraction)
                self.assertEqual(exact(baseline["consumptive_use_m3"]), consumption_from_boundary)
                self.assertEqual(exact(baseline["net_present_value"]), 0)
                baseline_cost = demand * (F("7.25") + return_fraction * F("2.50"))
                self.assertEqual(exact(metrics["annual_operating_cost"]), baseline_cost - saving)
                self.assertEqual(exact(baseline["annual_operating_cost"]), baseline_cost)
                cashflows = report["options"][0]["cashflows"]
                self.assertEqual([row["year"] for row in cashflows], list(range(years + 1)))
                self.assertEqual(exact(cashflows[0]["net_cashflow"]), -F(capital))
                self.assertEqual(exact(cashflows[0]["present_value"]), -F(capital))
                self.assertEqual(exact(cashflows[0]["discount_factor"]), 1)
                annual_pv = saving
                factor = F(1)
                for cashflow in cashflows[1:]:
                    annual_pv *= discount
                    factor *= discount
                    self.assertEqual(exact(cashflow["net_cashflow"]), saving)
                    self.assertEqual(exact(cashflow["present_value"]), annual_pv)
                    self.assertEqual(exact(cashflow["discount_factor"]), factor)
                self.assertEqual(sum((exact(row["present_value"]) for row in cashflows), F(0)), present_value)
                self.assertEqual(report["inputs"], document)
            negative_savings += saving < 0
            positive_savings += saving > 0
            checked += 1
        self.assertEqual(checked, 240)
        self.assertGreater(negative_savings, 0)
        self.assertGreater(positive_savings, 0)


if __name__ == "__main__":
    unittest.main()
