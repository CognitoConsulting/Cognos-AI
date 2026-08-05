from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


WORK_ITEM_ALIASES = {
    "beam": {"beam", "beams"},
    "column": {"column", "columns"},
    "footing": {"footing", "footings", "foundation", "foundations"},
    "slab": {"slab", "slabs"},
    "wall": {"wall", "walls", "retaining wall", "retaining walls"},
}

CONCRETE_ACTION_TERMS = {
    "cast",
    "casted",
    "casting",
    "concrete",
    "concreting",
    "pour",
    "poured",
    "pouring",
    "rcc",
    "rcc work",
}

WORD_NUMBERS = {
    "ek": 1,
    "one": 1,
    "two": 2,
    "do": 2,
    "three": 3,
    "teen": 3,
    "four": 4,
    "char": 4,
    "five": 5,
    "paanch": 5,
    "six": 6,
    "che": 6,
    "seven": 7,
    "saat": 7,
    "eight": 8,
    "aath": 8,
    "nine": 9,
    "nau": 9,
    "ten": 10,
    "dus": 10,
}


@dataclass(frozen=True)
class QuantityCalculation:
    work_item_type: str
    work_item_count: Decimal
    dimensions_m: dict[str, Decimal]
    calculated_quantity: Decimal
    calculated_unit: str
    calculation_method: str
    calculation_inputs: dict


def looks_like_concrete_work(lowered: str) -> bool:
    return _contains_any(lowered, CONCRETE_ACTION_TERMS)


def extract_work_item_type(lowered: str) -> str | None:
    for work_item_type, aliases in WORK_ITEM_ALIASES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            if re.search(rf"\b{re.escape(alias)}\b", lowered):
                return work_item_type
    return None


def extract_work_item_count(lowered: str, work_item_type: str | None) -> Decimal | None:
    if not work_item_type:
        return None

    aliases = WORK_ITEM_ALIASES.get(work_item_type, {work_item_type})
    alias_pattern = "|".join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True))
    number_pattern = r"\d+(?:\.\d+)?|" + "|".join(re.escape(word) for word in WORD_NUMBERS)

    before_match = re.search(
        rf"\b({number_pattern})\s*(?:nos|no|numbers|number)?\s*(?:of\s+)?(?:{alias_pattern})\b",
        lowered,
    )
    if before_match:
        return _parse_count(before_match.group(1))

    after_match = re.search(
        rf"\b(?:{alias_pattern})\s*(?:count|qty|quantity|nos|no|=|:|-|is|are)?\s*({number_pattern})\b",
        lowered,
    )
    if after_match:
        return _parse_count(after_match.group(1))

    return None


def extract_dimensions_m(text: str | None) -> dict[str, Decimal] | None:
    lowered = (text or "").lower()
    if not lowered:
        return None

    dimension_match = re.search(
        r"\b(?:(?:size|dimension|dimensions|dim|dims)\s*(?:is|are|=|:)?\s*)?"
        r"(\d+(?:\.\d+)?|\.\d+)\s*(mm|cm|m|meter|meters|metre|metres)?\s*"
        r"(?:x|×|\*| by )\s*"
        r"(\d+(?:\.\d+)?|\.\d+)\s*(mm|cm|m|meter|meters|metre|metres)?\s*"
        r"(?:x|×|\*| by )\s*"
        r"(\d+(?:\.\d+)?|\.\d+)\s*(mm|cm|m|meter|meters|metre|metres)?\b",
        lowered,
    )
    if dimension_match:
        first_unit = _normalize_dimension_unit(dimension_match.group(2))
        second_unit = _normalize_dimension_unit(dimension_match.group(4))
        third_unit = _normalize_dimension_unit(dimension_match.group(6))
        default_unit = first_unit or second_unit or third_unit or "m"
        return {
            "length": _to_meters(dimension_match.group(1), first_unit or default_unit),
            "width": _to_meters(dimension_match.group(3), second_unit or default_unit),
            "height": _to_meters(dimension_match.group(5), third_unit or default_unit),
        }

    labelled_values = _extract_labelled_dimensions(lowered)
    if labelled_values:
        return labelled_values

    return None


def calculate_concrete_volume(
    *,
    work_item_type: str | None,
    work_item_count: Decimal | float | int | None,
    dimensions_m: dict[str, Decimal] | None,
) -> QuantityCalculation | None:
    if not work_item_type or work_item_count is None or not dimensions_m:
        return None

    count = _decimal(work_item_count)
    length = _decimal(dimensions_m["length"])
    width = _decimal(dimensions_m["width"])
    height = _decimal(dimensions_m["height"])
    calculated_quantity = _round_quantity(count * length * width * height)

    return QuantityCalculation(
        work_item_type=work_item_type,
        work_item_count=count,
        dimensions_m={
            "length": _round_dimension(length),
            "width": _round_dimension(width),
            "height": _round_dimension(height),
        },
        calculated_quantity=calculated_quantity,
        calculated_unit="cum",
        calculation_method="count_x_length_x_width_x_height",
        calculation_inputs={
            "work_item_type": work_item_type,
            "work_item_count": _json_number(count),
            "dimensions_m": {
                "length": _json_number(length),
                "width": _json_number(width),
                "height": _json_number(height),
            },
            "formula": "count x length x width x height",
        },
    )


def calculation_to_extracted_data(calculation: QuantityCalculation) -> dict:
    return {
        "work_item_type": calculation.work_item_type,
        "work_item_count": _json_number(calculation.work_item_count),
        "dimensions_m": {
            key: _json_number(value) for key, value in calculation.dimensions_m.items()
        },
        "calculated_quantity": _json_number(calculation.calculated_quantity),
        "calculated_unit": calculation.calculated_unit,
        "calculation_method": calculation.calculation_method,
        "calculation_inputs": calculation.calculation_inputs,
    }


def format_calculation_summary(data: dict) -> str | None:
    calculated_quantity = data.get("calculated_quantity")
    calculated_unit = data.get("calculated_unit")
    dimensions = data.get("dimensions_m") or {}
    work_item_count = data.get("work_item_count")
    work_item_type = data.get("work_item_type")
    if not calculated_quantity or not calculated_unit or not dimensions:
        return None

    return (
        f"Calculated concrete volume: {_format_quantity(calculated_quantity)} {calculated_unit} "
        f"from {_format_quantity(work_item_count)} {work_item_type}(s) x "
        f"{_format_quantity(dimensions.get('length'))}m x "
        f"{_format_quantity(dimensions.get('width'))}m x "
        f"{_format_quantity(dimensions.get('height'))}m."
    )


def _extract_labelled_dimension(lowered: str, labels: set[str]) -> Decimal | None:
    label_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    match = re.search(
        rf"\b(?:{label_pattern})\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?|\.\d+)\s*"
        r"(mm|cm|m|meter|meters|metre|metres)?\b",
        lowered,
    )
    if not match:
        return None
    return _to_meters(match.group(1), _normalize_dimension_unit(match.group(2)) or "m")


def _extract_labelled_dimensions(lowered: str) -> dict[str, Decimal] | None:
    values = {
        "length": _extract_labelled_dimension(lowered, {"length", "len", "l"}),
        "width": _extract_labelled_dimension(lowered, {"width", "breadth", "b", "w"}),
        "height": _extract_labelled_dimension(lowered, {"height", "h"}),
        "depth": _extract_labelled_dimension(lowered, {"depth", "d"}),
        "thickness": _extract_labelled_dimension(lowered, {"thickness", "thk", "thick"}),
    }

    length = values["length"]
    width = values["width"]
    height = values["height"] or values["depth"]
    thickness = values["thickness"]

    if length and width and height:
        return {"length": length, "width": width, "height": height}

    if length and width and thickness:
        return {"length": length, "width": width, "height": thickness}

    if length and height and thickness:
        return {"length": length, "width": thickness, "height": height}

    if length and width and values["depth"]:
        return {"length": length, "width": width, "height": values["depth"]}

    return None


def _parse_count(value: str) -> Decimal:
    if value in WORD_NUMBERS:
        return Decimal(str(WORD_NUMBERS[value]))
    return Decimal(value)


def _normalize_dimension_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    normalized = unit.lower()
    if normalized == "mm":
        return "mm"
    if normalized == "cm":
        return "cm"
    return "m"


def _to_meters(value: str, unit: str) -> Decimal:
    decimal_value = Decimal(value)
    if unit == "mm":
        return decimal_value / Decimal("1000")
    if unit == "cm":
        return decimal_value / Decimal("100")
    return decimal_value


def _contains_any(text: str, terms: set[str]) -> bool:
    return any(re.search(rf"\b{re.escape(term)}\b", text) for term in terms)


def _decimal(value: Decimal | float | int | str) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _round_quantity(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _round_dimension(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP).normalize()


def _json_number(value: Decimal | float | int | str | None) -> float | None:
    if value is None:
        return None
    return float(_decimal(value))


def _format_quantity(value: object) -> str:
    if value is None:
        return "-"
    decimal_value = _decimal(value)
    if decimal_value == decimal_value.to_integral_value():
        return str(int(decimal_value))
    return format(decimal_value.normalize(), "f")
