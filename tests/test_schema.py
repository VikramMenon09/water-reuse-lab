"""Schema boundaries, provenance preservation and malformed-input behavior."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
from decimal import Inexact, Rounded, localcontext
from fractions import Fraction
import json
import unittest

from water_reuse_lab.schema import InputError, MAX_INPUT_BYTES, load_config


def document():
    return {
        "schema_version": 1,
        "title": "Hypothetical process-water example",
        "input_basis": "hypothetical",
        "currency": "USD",
        "price_basis": "Constant 2026 USD; hypothetical prices",
        "provenance": "Every quantity is invented for testing, not measured data.",
        "annual_process_demand_m3": "100000.000",
        "consumptive_fraction": "0.1",
        "water_supply_cost_per_m3": "1.2",
        "wastewater_cost_per_m3": "1",
        "electricity_cost_per_kwh": "0.18",
        "real_discount_rate": "0.05",
        "analysis_years": 10,
        "options": [{
            "id": "moderate",
            "label": "Hypothetical moderate reuse",
            "notes": "Invented test assumptions, no treatment design or quality claim.",
            "treated_fraction": "0.5",
            "recovery_fraction": "0.75",
            "treatment_kwh_per_m3_feed": "0.8",
            "other_treatment_cost_per_m3_feed": "0.35",
            "fixed_annual_cost": "15000",
            "capital_cost": "250000",
        }],
    }


def encoded(value):
    return json.dumps(value, ensure_ascii=True).encode("utf-8")


class SchemaTests(unittest.TestCase):
    def test_exact_parsing_and_original_decimal_tokens(self):
        supplied = document()
        supplied["annual_process_demand_m3"] = "00100000.000000000001"
        result = load_config(encoded(supplied))
        self.assertEqual(result.annual_process_demand_m3, Fraction(100000000000000001, 10**12))
        self.assertEqual(result.electricity_cost_per_kwh, Fraction(9, 50))
        self.assertEqual(result.options[0].other_treatment_cost_per_m3_feed, Fraction(7, 20))
        self.assertEqual(result.original, supplied)
        self.assertEqual(result.original["annual_process_demand_m3"], "00100000.000000000001")
        self.assertIsInstance(result.options, tuple)

    def test_dataclasses_are_frozen(self):
        scenario = load_config(encoded(document()))
        with self.assertRaises(FrozenInstanceError):
            scenario.currency = "EUR"
        with self.assertRaises(FrozenInstanceError):
            scenario.options[0].capital_cost = Fraction(0)

    def test_user_supplied_and_printable_unicode_retained(self):
        supplied = document()
        supplied["input_basis"] = "user_supplied"
        supplied["title"] = "Économie 水"
        supplied["currency"] = "ZZZ"
        self.assertEqual(load_config(encoded(supplied)).original, supplied)

    def test_independent_of_ambient_decimal_context(self):
        supplied = document()
        supplied["consumptive_fraction"] = "0.123456789012"
        with localcontext() as context:
            context.prec = 2
            context.traps[Inexact] = True
            context.traps[Rounded] = True
            scenario = load_config(encoded(supplied))
        self.assertEqual(scenario.consumptive_fraction, Fraction(123456789012, 10**12))

    def test_numeric_lower_and_upper_bounds(self):
        supplied = document()
        supplied.update({
            "annual_process_demand_m3": "1000000000",
            "consumptive_fraction": "1", "real_discount_rate": "1",
            "water_supply_cost_per_m3": "1000000",
            "wastewater_cost_per_m3": "0", "electricity_cost_per_kwh": "1000000",
            "analysis_years": 50,
        })
        supplied["options"][0].update({
            "treated_fraction": "0", "recovery_fraction": "1",
            "treatment_kwh_per_m3_feed": "1000000",
            "other_treatment_cost_per_m3_feed": "0",
            "fixed_annual_cost": "1000000000000", "capital_cost": "1000000000000",
        })
        load_config(encoded(supplied))
        supplied["annual_process_demand_m3"] = "0.000000000001"
        supplied["analysis_years"] = 1
        load_config(encoded(supplied))

    def test_all_top_decimal_bounds_rejected(self):
        over = {
            "annual_process_demand_m3": "1000000000.000000000001",
            "consumptive_fraction": "1.000000000001",
            "water_supply_cost_per_m3": "1000000.000000000001",
            "wastewater_cost_per_m3": "1000000.000000000001",
            "electricity_cost_per_kwh": "1000000.000000000001",
            "real_discount_rate": "1.000000000001",
        }
        for field, value in over.items():
            with self.subTest(field=field):
                supplied = document(); supplied[field] = value
                with self.assertRaisesRegex(InputError, field):
                    load_config(encoded(supplied))
        supplied = document(); supplied["annual_process_demand_m3"] = "0.000"
        with self.assertRaisesRegex(InputError, "annual_process_demand_m3"):
            load_config(encoded(supplied))

    def test_all_option_decimal_bounds_rejected(self):
        over = {
            "treated_fraction": "1.000000000001", "recovery_fraction": "1.000000000001",
            "treatment_kwh_per_m3_feed": "1000000.000000000001",
            "other_treatment_cost_per_m3_feed": "1000000.000000000001",
            "fixed_annual_cost": "1000000000000.000000000001",
            "capital_cost": "1000000000000.000000000001",
        }
        for field, value in over.items():
            with self.subTest(field=field):
                supplied = document(); supplied["options"][0][field] = value
                with self.assertRaisesRegex(InputError, field):
                    load_config(encoded(supplied))

    def test_invalid_decimal_tokens(self):
        invalid = ["", "-1", "+1", "1e2", "1E2", "1.", ".5", " 1", "1 ", "1\n",
                   "1_000", "NaN", "Infinity", "1,2", "０.５", "0.0000000000001",
                   "0" * 65, True, False, None, 1, 0.2, [], {}]
        for value in invalid:
            with self.subTest(value=value):
                supplied = document(); supplied["consumptive_fraction"] = value
                with self.assertRaises(InputError):
                    load_config(encoded(supplied))

    def test_decimal_character_limit_inclusive(self):
        supplied = document(); supplied["consumptive_fraction"] = "0" * 63 + "1"
        self.assertEqual(load_config(encoded(supplied)).consumptive_fraction, 1)

    def test_integer_fields_reject_boolean_coercion_and_range_errors(self):
        for field, invalid in [("schema_version", [True, False, "1", None, 0, 2, 1.0]),
                               ("analysis_years", [True, False, "10", None, 0, 51, -1, 10.0])]:
            for value in invalid:
                with self.subTest(field=field, value=value):
                    supplied = document(); supplied[field] = value
                    with self.assertRaises(InputError):
                        load_config(encoded(supplied))

    def test_missing_and_unknown_top_keys(self):
        for field in document():
            with self.subTest(field=field):
                supplied = document(); del supplied[field]
                with self.assertRaisesRegex(InputError, "missing field"):
                    load_config(encoded(supplied))
        supplied = document(); supplied["silent_typo"] = "1"
        with self.assertRaisesRegex(InputError, "unknown field"):
            load_config(encoded(supplied))

    def test_missing_and_unknown_option_keys(self):
        for field in document()["options"][0]:
            with self.subTest(field=field):
                supplied = document(); del supplied["options"][0][field]
                with self.assertRaisesRegex(InputError, "missing field"):
                    load_config(encoded(supplied))
        supplied = document(); supplied["options"][0]["extra"] = "1"
        with self.assertRaisesRegex(InputError, "unknown field"):
            load_config(encoded(supplied))

    def test_duplicate_json_keys_at_all_object_depths(self):
        raw = encoded(document())
        for changed in [raw.replace(b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1'),
                        raw.replace(b'"treated_fraction": "0.5"', b'"treated_fraction": "0.5", "treated_fraction": "1"'),
                        br'{"\u0074itle": "a", "title": "b"}']:
            with self.subTest(raw=changed[:70]):
                with self.assertRaisesRegex(InputError, "duplicate JSON field"):
                    load_config(changed)

    def test_wrong_top_object_types(self):
        for value in [[], None, True, 1, "scenario"]:
            with self.subTest(value=value):
                with self.assertRaisesRegex(InputError, "must be an object"):
                    load_config(encoded(value))

    def test_option_array_shape_and_count(self):
        for value in [None, {}, "options", True, [], [None], ["option"], [True]]:
            with self.subTest(value=value):
                supplied = document(); supplied["options"] = value
                with self.assertRaises(InputError):
                    load_config(encoded(supplied))
        for count in [8, 9]:
            supplied = document()
            supplied["options"] = [dict(deepcopy(supplied["options"][0]), id=f"option-{i}") for i in range(count)]
            if count == 8:
                self.assertEqual(len(load_config(encoded(supplied)).options), 8)
            else:
                with self.assertRaises(InputError):
                    load_config(encoded(supplied))

    def test_identifiers_are_unique_safe_and_not_baseline(self):
        for identifier in ["baseline", "A", "1first", "=SUM(A1)", "bad/id", "x\n", "x" * 49, "é", None, True]:
            with self.subTest(identifier=identifier):
                supplied = document(); supplied["options"][0]["id"] = identifier
                with self.assertRaises(InputError):
                    load_config(encoded(supplied))
        supplied = document(); supplied["options"].append(deepcopy(supplied["options"][0]))
        with self.assertRaisesRegex(InputError, "unique"):
            load_config(encoded(supplied))
        supplied = document(); supplied["options"][0]["id"] = "x" * 48
        load_config(encoded(supplied))

    def test_text_limits_and_nonprintable_text(self):
        locations = [("title", 200), ("price_basis", 300), ("provenance", 4000),
                     ("label", 200), ("notes", 2000)]
        for field, limit in locations:
            for value in ["", "   ", "a\nb", "\x1b[31mred", "a\tb", "\ud800", "a\u202eb", "x" * (limit + 1), 5, None]:
                with self.subTest(field=field, value=repr(value)[:60]):
                    supplied = document()
                    target = supplied["options"][0] if field in {"label", "notes"} else supplied
                    target[field] = value
                    with self.assertRaises(InputError):
                        load_config(encoded(supplied))
            supplied = document()
            target = supplied["options"][0] if field in {"label", "notes"} else supplied
            target[field] = "x" * limit
            load_config(encoded(supplied))

    def test_currency_and_basis_enums(self):
        for field, values in [("currency", ["usd", "US", "USDD", "$US", "ＵＳＤ", True, None]),
                              ("input_basis", ["observed", "Hypothetical", [], True, None])]:
            for value in values:
                with self.subTest(field=field, value=value):
                    supplied = document(); supplied[field] = value
                    with self.assertRaises(InputError):
                        load_config(encoded(supplied))

    def test_size_bytes_type_encoding_and_bom(self):
        raw = encoded(document())
        self.assertEqual(load_config(raw + b" " * (MAX_INPUT_BYTES - len(raw))).schema_version, 1)
        for value in [raw + b" " * (MAX_INPUT_BYTES - len(raw) + 1), raw.decode(), bytearray(raw), None,
                      b"\xff", b"\xef\xbb\xbf" + raw]:
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(InputError):
                    load_config(value)

    def test_malformed_json_and_excessive_nesting(self):
        for raw in [b"", b"{", b'{"title":}', b"{}{}", b"[" * 2000 + b"0" + b"]" * 2000,
                    b'{"title": "literal\nline"}', b"/*comment*/{}"]:
            with self.subTest(raw=raw[:60]):
                with self.assertRaises(InputError):
                    load_config(raw)

    def test_nonfinite_and_enormous_json_numbers(self):
        for token in [b"NaN", b"Infinity", b"-Infinity", b"9" * 5000, b"1e999999", b"1.000"]:
            with self.subTest(token=token[:20]):
                raw = encoded(document()).replace(b'"analysis_years": 10', b'"analysis_years": ' + token)
                with self.assertRaises(InputError):
                    load_config(raw)

    def test_error_messages_bound_and_escape_unknown_keys(self):
        supplied = document(); supplied["\x1b\n" + "x" * 10000] = 1
        with self.assertRaises(InputError) as caught:
            load_config(encoded(supplied))
        message = str(caught.exception)
        self.assertLess(len(message), 200)
        self.assertNotIn("\x1b", message)
        self.assertNotIn("\n", message)


if __name__ == "__main__":
    unittest.main()
