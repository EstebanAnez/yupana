"""What one row of a result is: a supplier, an order, a part. Read from column names and labels,
the plan's grouping, or the ready made table the rows come from."""

ENTITIES = (  # (words in a column name or label, what one row is)
    (("purchase order", "ebeln"), "purchase order"),
    (("aufnr", "order"), "order"),
    (("lifnr", "vendor", "supplier"), "supplier"),
    (("buyer", "ekgrp"), "buyer"),
    (("category", "matkl"), "category"),
    (("matnr", "material", "part", "component"), "part"),
)


def entity(name: str, label: str = "") -> str:
    """The thing a column names or counts, or "row" when its words do not say."""
    words = f"{name} {label}".lower()
    return next((thing for keys, thing in ENTITIES if any(k in words for k in keys)), "row")


def plural(word: str, n: int = 2) -> str:
    """supplier -> suppliers, category -> categories, PO line -> PO lines."""
    if n == 1:
        return word
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return word[:-1] + "ies"
    return word if word.endswith("s") else word + "s"
