"""Strict, bounded version-one scenario parsing with exact decimal values."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import json
import re
from typing import Any


MAX_INPUT_BYTES = 131_072
_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]{1,12})?\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[a-z][a-z0-9_-]{0,47}\Z", re.ASCII)
_CURRENCY = re.compile(r"[A-Z]{3}\Z", re.ASCII)
_TOP_KEYS = frozenset(
    {
        "schema_version", "title", "input_basis", "currency", "price_basis",
        "provenance", "annual_process_demand_m3", "consumptive_fraction",
        "water_supply_cost_per_m3", "wastewater_cost_per_m3",
        "electricity_cost_per_kwh", "real_discount_rate", "analysis_years",
        "options",
    }
)
_OPTION_KEYS = frozenset(
    {
        "id", "label", "notes", "treated_fraction", "recovery_fraction",
        "treatment_kwh_per_m3_feed", "other_treatment_cost_per_m3_feed",
        "fixed_annual_cost", "capital_cost",
    }
)


class InputError(ValueError):
    """A scenario cannot be safely interpreted under the supported schema."""


@dataclass(frozen=True)
class Option:
    id: str
    label: str
    notes: str
    treated_fraction: Fraction
    recovery_fraction: Fraction
    treatment_kwh_per_m3_feed: Fraction
    other_treatment_cost_per_m3_feed: Fraction
    fixed_annual_cost: Fraction
    capital_cost: Fraction


@dataclass(frozen=True)
class Scenario:
    schema_version: int
    title: str
    input_basis: str
    currency: str
    price_basis: str
    provenance: str
    annual_process_demand_m3: Fraction
    consumptive_fraction: Fraction
    water_supply_cost_per_m3: Fraction
    wastewater_cost_per_m3: Fraction
    electricity_cost_per_kwh: Fraction
    real_discount_rate: Fraction
    analysis_years: int
    options: tuple[Option, ...]
    original: dict[str, Any]


def _key_display(key: str) -> str:
    # Do not leak terminal control characters or enormous source text in errors.
    return ascii(key[:60]) + ("..." if len(key) > 60 else "")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"duplicate JSON field {_key_display(key)}")
        result[key] = value
    return result


def _bounded_integer(token: str) -> int:
    # The only JSON numbers allowed by the schema are small integer selectors.
    if len(token) > 16:
        raise InputError("JSON integer is too long")
    return int(token)


def _reject_float(_token: str) -> Any:
    raise InputError("decimal quantities must be fixed-point strings, not JSON numbers")


def _reject_constant(_token: str) -> Any:
    raise InputError("non-finite JSON numbers are not supported")


def _object(value: Any, expected: frozenset[str], path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"{path} must be an object")
    extra = set(value) - expected
    if extra:
        key = min(extra)
        raise InputError(f"{path} has unknown field {_key_display(key)}")
    missing = expected - set(value)
    if missing:
        raise InputError(f"{path} is missing field {min(missing)!r}")
    return value


def _text(value: Any, limit: int, path: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or not value.isprintable()
    ):
        raise InputError(f"{path} must be nonempty printable text of at most {limit} characters")
    return value


def _decimal(value: Any, maximum: int, path: str, *, positive: bool = False) -> Fraction:
    if (
        not isinstance(value, str)
        or len(value) > 64
        or not _DECIMAL.fullmatch(value)
    ):
        raise InputError(
            f"{path} must be an unsigned fixed-point decimal string with at most "
            "12 fractional digits and 64 characters"
        )
    result = Fraction(value)
    if result > maximum or (positive and result == 0):
        lower = "greater than 0" if positive else "at least 0"
        raise InputError(f"{path} must be {lower} and at most {maximum}")
    return result


def _integer(value: Any, minimum: int, maximum: int, path: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f"{path} must be an integer from {minimum} through {maximum}")
    return value


def _option(value: Any, index: int) -> Option:
    path = f"options[{index}]"
    obj = _object(value, _OPTION_KEYS, path)
    identifier = obj["id"]
    if not isinstance(identifier, str) or not _IDENTIFIER.fullmatch(identifier):
        raise InputError(f"{path}.id must match [a-z][a-z0-9_-]{{0,47}}")
    if identifier == "baseline":
        raise InputError(f"{path}.id cannot use the reserved identifier 'baseline'")
    return Option(
        id=identifier,
        label=_text(obj["label"], 200, f"{path}.label"),
        notes=_text(obj["notes"], 2000, f"{path}.notes"),
        treated_fraction=_decimal(obj["treated_fraction"], 1, f"{path}.treated_fraction"),
        recovery_fraction=_decimal(obj["recovery_fraction"], 1, f"{path}.recovery_fraction"),
        treatment_kwh_per_m3_feed=_decimal(
            obj["treatment_kwh_per_m3_feed"], 10**6, f"{path}.treatment_kwh_per_m3_feed"
        ),
        other_treatment_cost_per_m3_feed=_decimal(
            obj["other_treatment_cost_per_m3_feed"], 10**6, f"{path}.other_treatment_cost_per_m3_feed"
        ),
        fixed_annual_cost=_decimal(obj["fixed_annual_cost"], 10**12, f"{path}.fixed_annual_cost"),
        capital_cost=_decimal(obj["capital_cost"], 10**12, f"{path}.capital_cost"),
    )


def load_config(raw: bytes) -> Scenario:
    """Parse bounded UTF-8 JSON without coercion or rounding of source decimals.

    ``original`` retains the parsed input and its original decimal string tokens;
    preserving exact whitespace and encoding is the export layer's responsibility.
    """
    if not isinstance(raw, bytes):
        raise InputError("input must be bytes")
    if len(raw) > MAX_INPUT_BYTES:
        raise InputError(f"input exceeds the {MAX_INPUT_BYTES}-byte limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError("input must be UTF-8 JSON") from exc
    if text.startswith("\ufeff"):
        raise InputError("UTF-8 byte order marks are not supported")
    try:
        document = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_int=_bounded_integer,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from exc
    except RecursionError as exc:
        raise InputError("JSON nesting is too deep") from exc
    obj = _object(document, _TOP_KEYS, "input")
    schema_version = _integer(obj["schema_version"], 1, 1, "schema_version")
    title = _text(obj["title"], 200, "title")
    basis = obj["input_basis"]
    if not isinstance(basis, str) or basis not in ("hypothetical", "user_supplied"):
        raise InputError("input_basis must be 'hypothetical' or 'user_supplied'")
    currency = obj["currency"]
    if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
        raise InputError("currency must contain exactly three uppercase ASCII letters")
    price_basis = _text(obj["price_basis"], 300, "price_basis")
    provenance = _text(obj["provenance"], 4000, "provenance")
    supplied_options = obj["options"]
    if not isinstance(supplied_options, list) or not 1 <= len(supplied_options) <= 8:
        raise InputError("options must be an array with 1 through 8 entries")
    options = tuple(_option(value, index) for index, value in enumerate(supplied_options))
    if len({option.id for option in options}) != len(options):
        raise InputError("option identifiers must be unique")
    return Scenario(
        schema_version=schema_version,
        title=title,
        input_basis=basis,
        currency=currency,
        price_basis=price_basis,
        provenance=provenance,
        annual_process_demand_m3=_decimal(
            obj["annual_process_demand_m3"], 10**9, "annual_process_demand_m3", positive=True
        ),
        consumptive_fraction=_decimal(obj["consumptive_fraction"], 1, "consumptive_fraction"),
        water_supply_cost_per_m3=_decimal(
            obj["water_supply_cost_per_m3"], 10**6, "water_supply_cost_per_m3"
        ),
        wastewater_cost_per_m3=_decimal(obj["wastewater_cost_per_m3"], 10**6, "wastewater_cost_per_m3"),
        electricity_cost_per_kwh=_decimal(
            obj["electricity_cost_per_kwh"], 10**6, "electricity_cost_per_kwh"
        ),
        real_discount_rate=_decimal(obj["real_discount_rate"], 1, "real_discount_rate"),
        analysis_years=_integer(obj["analysis_years"], 1, 50, "analysis_years"),
        options=options,
        original=obj,
    )
