"""Finds totals that would count a row twice because of a join.

A joined table is safe when the join compares its whole key: spend_lines to vendor_facts on LIFNR
repeats no PO line. spend_lines to receipt_lines on EBELN alone does, because an order has many
lines.
"""

from sqlglot import exp

from ai.lineage import Lineage, branches

LINE = {"ebeln", "ebelp"}
KEYS = {
    "vendor_facts": {"lifnr"}, "category_facts": {"matkl"}, "stock_facts": {"matnr"},
    "price_spreads": {"matnr"}, "price_trends": {"lifnr", "matnr"},
    "contracts_by_part": {"lifnr", "matnr"}, "order_risk": {"aufnr"},
    "order_risk_parts": {"aufnr", "matnr", "lifnr"}, "defect_months": {"lifnr", "month"},
    "order_open_supply": {"aufnr", "matnr", "lifnr"},
    "inspection_lots": {"prueflos"}, "data_health": set(), "spend_lines": LINE,
    "receipt_lines": LINE, "savings_lines": LINE, "avoidance_lines": LINE, "maverick_lines": LINE,
    "managed_lines": LINE, "ppv_lines": LINE, "po_lines": LINE, "delivery_lines": LINE,
    "lfa1": {"lifnr"}, "clean_vendors": {"lifnr"},
}  # fmt: skip
SAP_KEYS = {"ekko": {"ebeln"}, "ekpo": LINE, "eket": LINE, "ekbe": LINE, "qals": {"prueflos"},
            "afko": {"aufnr"}, "resb": {"aufnr", "matnr"}, "mard": {"matnr"}, "mara": {"matnr"},
            "t024": {"ekgrp"}, "t023t": {"matkl"}}  # fmt: skip
KEYS |= {prefix + name: key for name, key in SAP_KEYS.items() for prefix in ("", "clean_")}
IDS = set().union(*KEYS.values(), {"check_name"})

ADD_UP_FIRST = (
    "This join can repeat rows, so the total would count twice. Join on the whole key (EBELN and "
    "EBELP for lines), or add up each table in its own subquery first and then join. For orders, "
    "order_risk alone already lists the value, components, suppliers, reasons and evidence."
)


def repeats(
    value: exp.Expression, select: exp.Select, lineage: Lineage, after: bool, seen: tuple = ()
) -> str:
    """Why adding up this value would count rows twice, or nothing if it would not.

    `after` is true when the total is made from the finished rows of this SELECT, so that its
    DISTINCT has already removed what a join repeated.
    """
    if any(select is one for one in seen):
        return ""
    columns = _added(value)
    sources = lineage.sources.get(id(select), {})
    names = {column.table.lower() for column in columns}
    loose = {name for name in sources if not _keyed(name, sources[name], select, lineage)}
    if columns and len(sources) > 1 and loose and not all(loose <= {name} for name in names):
        if after and select.args.get("distinct") and _only_from(names, select):
            return ""
        if "" in names:
            return "With a join, write the table name before every column that is added up."
        return ADD_UP_FIRST
    for column in columns:
        for name, source in sources.items():
            if column.table.lower() not in ("", name) or isinstance(source, exp.Table):
                continue
            for inner in branches(source.expression):
                made = _output(inner, column.name.lower(), source.outer_columns)
                if made is None or inner.args.get("group") or inner.args.get("qualify"):
                    continue
                if not _aggregated(made):
                    if reason := repeats(made, inner, lineage, True, (*seen, select)):
                        return reason
    return ""


def _added(value: exp.Expression) -> list[exp.Column]:
    """The columns whose values are added up, without those that only decide which rows count."""
    columns = list(value.find_all(exp.Column))
    counted = []
    for column in columns:
        node, condition = column, False
        while node is not value and node.parent is not None:
            condition |= isinstance(node.parent, exp.If) and node is node.parent.this
            node = node.parent
        if not condition:
            counted.append(column)
    return counted or columns


def _keyed(name: str, source, select: exp.Select, lineage: Lineage) -> bool:
    """The join finds at most one row of this source for each row of the others."""
    key = _key(source, lineage)
    return key is not None and key <= _compared(name, select)


def _compared(name: str, select: exp.Select) -> set[str]:
    """Columns of this source that the SELECT sets equal to something outside it."""
    joins = select.args.get("joins") or []
    found = {i.name.lower() for join in joins for i in join.args.get("using") or []}
    where = select.args.get("where")
    conditions = [join.args.get("on") for join in joins] + [where.this if where else None]
    for condition in conditions:
        parts = condition.flatten() if isinstance(condition, exp.And) else [condition]
        for part in parts:
            if not isinstance(part, exp.EQ):
                continue
            for side, other in ((part.left, part.right), (part.right, part.left)):
                outside = all(c.table.lower() != name for c in other.find_all(exp.Column))
                if isinstance(side, exp.Column) and side.table.lower() == name and outside:
                    found.add(side.name.lower())
    return found


def _key(source, lineage: Lineage) -> set[str] | None:
    """The columns that tell the rows of a table or subquery apart. None when not known."""
    if isinstance(source, exp.Table):
        return KEYS.get(source.name.lower())
    query = source.expression
    if not isinstance(query, exp.Select):
        return None
    outputs = {column.alias_or_name.lower(): column.unalias() for column in query.selects}
    group = query.args.get("group")
    if group or query.args.get("distinct") or any(map(_aggregated, outputs.values())):
        plain = {name: made for name, made in outputs.items() if not _aggregated(made)}
        ids = {name for name, made in plain.items() if IDS & {name, made.name.lower()}}
        shown = {made.name.lower() for made in plain.values()} | set(plain)
        grouped = {c.name.lower() for c in group.find_all(exp.Column)} if group else set()
        return None if (grouped & IDS) - shown else ids or set(plain)
    sources = lineage.sources.get(id(query), {})
    for name, inner in sources.items():
        others = [other for other in sources if other != name]
        key = _key(inner, lineage)
        if key is None or not all(_keyed(o, sources[o], query, lineage) for o in others):
            continue
        renamed = {
            made.name.lower(): alias
            for alias, made in outputs.items()
            if isinstance(made, exp.Column) and made.table.lower() in ("", name)
        }
        if any(column.is_star for column in query.selects):
            renamed = {column: column for column in key} | renamed
        if key <= renamed.keys():
            return {renamed[column] for column in key}
    return None


def _output(select: exp.Select, name: str, renamed: list[str]) -> exp.Expression | None:
    """The expression behind one result column. A star passes the column on as it is."""
    names = [n.lower() for n in renamed] or [c.alias_or_name.lower() for c in select.selects]
    if name in names and names.index(name) < len(select.selects):
        return select.selects[names.index(name)].unalias()
    for column in select.selects:
        if column.is_star:
            return exp.column(name, table=column.table if isinstance(column, exp.Column) else None)
    return None


def _aggregated(made: exp.Expression) -> bool:
    return any(node.find_ancestor(exp.Window) is None for node in made.find_all(exp.AggFunc))


def _only_from(names: set[str], select: exp.Select) -> bool:
    """Every result column comes from the table that is added up, so DISTINCT leaves its rows."""
    shared = {
        i.name.lower() for j in select.args.get("joins") or [] for i in j.args.get("using") or []
    }
    return len(names) == 1 and all(
        column.table.lower() in names or column.name.lower() in shared
        for made in select.selects
        for column in made.find_all(exp.Column)
    )
