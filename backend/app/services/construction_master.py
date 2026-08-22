from __future__ import annotations

import re


MASTER_UNIT_ALIASES = {
    "sqm": {"sqm", "sq m", "sq. m", "square meter", "square meters", "square metre", "square metres", "m2", "m²"},
    "sqft": {"sqft", "sq ft", "sft", "square feet", "square foot", "ft2", "ft²"},
    "cum": {"cum", "cu m", "m3", "m³", "cubic m", "cubic meter", "cubic meters", "cubic metre", "cubic metres", "cu.m"},
    "nos": {"nos", "no", "no.", "number", "numbers", "unit", "units", "pcs", "pc", "pieces", "piece", "ea"},
    "m": {"m", "meter", "meters", "metre", "metres", "mt"},
    "lm": {"lm", "lineal meter", "lineal meters", "linear meter", "linear meters", "running meter", "running meters", "running m", "rm", "rmt"},
    "ton": {"ton", "tons", "tonne", "tonnes", "t", "mt"},
    "kg": {"kg", "kgs", "kilogram", "kilograms"},
    "day": {"day", "days", "man-day", "man-days", "md"},
    "hrs": {"hr", "hrs", "hour", "hours"},
    "percent": {"%", "percent", "per cent"},
    "walls": {"wall", "walls", "partition", "partitions"},
    "ls": {"ls", "lump sum", "lumpsum"},
}

MASTER_UNIT_TERMS = {
    alias for aliases in MASTER_UNIT_ALIASES.values() for alias in aliases
}

MASTER_ACTIVITY_ALIASES = {
    "backfilling": {"backfilling", "soil filling", "sand filling", "earth backfill", "compaction"},
    "beam works": {"beam works", "beam reinforcement", "beam shuttering", "beam concreting"},
    "brickwork": {
        "brickwork",
        "brick wall",
        "brick masonry",
        "brick laying",
        "flyash brick",
        "clay brick",
        "aac block wall",
        "blockwork",
        "block work",
    },
    "cleaning & snagging": {"cleaning & snagging", "site cleaning", "final cleaning", "defect rectification"},
    "column works": {"column works", "column reinforcement", "column shuttering", "column casting"},
    "concrete wall": {"concrete wall", "rcc wall", "concrete retaining wall", "shear wall", "pcc wall"},
    "concreting": {"concreting", "rcc pour", "casting", "slab casting", "column casting", "beam casting", "deck pour"},
    "deshuttering": {"deshuttering", "remove shuttering"},
    "door frame installation": {"door frame installation", "wooden door frame fixing", "aluminium door frame", "steel door frame"},
    "door shutter installation": {"door shutter installation", "door fixing", "wooden door", "flush door", "steel door installation"},
    "drainage piping": {"drainage piping", "waste water pipes", "pvc drainage", "soil stack", "sewer line"},
    "drywall": {"drywall", "gypsum board wall", "drywall partition", "stud wall", "plasterboard wall"},
    "electrical conduiting & wiring": {"electrical conduiting", "electrical wiring", "conduit laying", "wire pulling", "cabling"},
    "electrical equipment": {"electrical equipment", "electrical room", "switchgear", "transformer"},
    "electrical fixtures": {"electrical fixtures", "light fittings", "fans", "sockets", "switches"},
    "excavation": {"excavation", "digging", "earthwork", "trenching", "site cut"},
    "external cladding": {"external cladding", "acp cladding", "stone cladding", "facade panels"},
    "external painting": {"external painting", "exterior paint", "weather coat"},
    "false ceiling": {"false ceiling", "gypsum ceiling", "grid ceiling", "acoustic ceiling"},
    "fire equipment installation": {"fire equipment installation", "hydrant", "sprinkler heads"},
    "fire piping": {"fire piping", "sprinkler line installation", "fire line installation", "hydrant piping"},
    "fire pump room installation": {"fire pump room installation", "fire pump room"},
    "floor tiling": {"floor tiling", "ceramic tiles", "vitrified tiles", "granite flooring", "marble flooring"},
    "foundation works": {"foundation works", "footing construction", "pile cap", "raft foundation", "isolated footing"},
    "glass works": {"glass works", "glazing", "curtain wall", "glass panels"},
    "hvac ducting": {"hvac ducting", "gi ducts", "flexible ducts", "duct installation"},
    "hvac grills & diffusers": {"hvac grills", "hvac diffusers", "air grills", "diffusers", "supply air outlets", "return air outlets"},
    "hvac unit installation": {"hvac unit installation", "ahu installation", "vrf unit fixing", "split ac installation"},
    "landscaping planting": {"landscaping planting", "turfing", "planting shrubs", "tree plantation"},
    "painting": {"painting", "wall paint", "primer", "emulsion", "distemper", "enamel paint"},
    "painting interior": {"painting interior", "interior paint", "emulsion paint"},
    "panel board installation": {"panel board installation", "db fixing", "electrical panel", "switchboard installation"},
    "paneling": {"paneling", "panelling", "wooden panelling", "mdf wall panels", "cladding"},
    "paving pathways": {"paving", "pathways", "interlocking pavers", "stone paving", "concrete paving"},
    "pcc": {"pcc", "plain cement concrete"},
    "piling": {"piling", "pile boring", "driven piles", "micropiles", "pile installation"},
    "plastering": {"plastering", "plaster finish", "wall plaster", "cement plaster", "skim coat"},
    "plumbing fixtures": {"plumbing fixtures", "basin fixing", "wc fixing", "urinal installation", "faucet installation"},
    "plumbing piping": {"plumbing piping", "water supply pipes", "cpvc piping", "gi piping", "ppr piping"},
    "pop cornice mouldings": {"pop cornice", "pop mouldings", "pop", "cornice"},
    "rebar cutting & bending": {"rebar cutting", "rebar bending", "steel cutting", "reinforcement cutting", "tmt bar cutting"},
    "rebar tying & placement": {"rebar tying", "rebar placement", "reinforcement fixing", "steel tying", "bar bending schedule work", "tmt placement"},
    "screeding": {"screeding", "floor screed", "levelling coat", "cement screed"},
    "shuttering": {"shuttering", "centering", "form setting", "moulds for concrete", "falsework", "formwork"},
    "slab casting": {"slab casting", "rcc slab pour", "deck slab casting", "floor slab concreting"},
    "slab finishing": {"slab finishing", "trowelling", "float finish", "power float finish", "screeding"},
    "stone flooring": {"stone flooring", "granite floor", "marble floor", "kota stone"},
    "testing & commissioning": {"testing", "pressure test", "commissioning", "trial run"},
    "wall covering": {"wall covering", "wallpaper", "vinyl wallpaper", "decorative wall covering"},
    "waterproofing external": {"roof waterproofing", "terrace waterproofing", "basement waterproofing", "external wall waterproofing"},
    "waterproofing internal": {"bathroom waterproofing", "kitchen waterproofing", "wet area waterproofing"},
    "window frame installation": {"window frame installation", "aluminium window frame fixing", "upvc window frame"},
    "window shutter installation": {"window shutter installation", "glass shutter fixing", "window panels", "window glazing"},
    "wooden flooring": {"wooden flooring", "laminate floor", "timber floor", "parquet flooring"},
}


def normalize_unit_alias(value: str | None) -> str | None:
    normalized = _normalize_text(value)
    if not normalized:
        return None
    for canonical, aliases in MASTER_UNIT_ALIASES.items():
        if normalized in {_normalize_text(alias) for alias in aliases}:
            return canonical
    return normalized


def merge_alias_maps(*maps: dict[str, set[str]]) -> dict[str, set[str]]:
    merged: dict[str, set[str]] = {}
    for alias_map in maps:
        for canonical, aliases in alias_map.items():
            normalized_canonical = _normalize_text(canonical)
            merged.setdefault(normalized_canonical, set()).add(normalized_canonical)
            merged[normalized_canonical].update(
                _normalize_text(alias) for alias in aliases if _normalize_text(alias)
            )
    return merged


def _normalize_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())
