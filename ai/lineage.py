"""Traces a column of a query back to the tables it comes from, through aliases, WITH and UNION.

The analyst's checks need it: renaming hard_savings must not hide what it is.
"""

from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope

Origins = frozenset[tuple[str, str]]  # (table, column), lower case


class Lineage:
    def __init__(self, tree: exp.Query):
        self.tree = tree
        self.sources = {
            id(scope.expression): {
                name.lower(): source for name, (_, source) in scope.selected_sources.items()
            }
            for scope in traverse_scope(tree)
        }

    def of(self, node: exp.Expression, seen: frozenset = frozenset()) -> Origins:
        """Everything the value of this expression is made from. Filters inside it do not count."""
        found = set()
        for column in node.find_all(exp.Column):
            where = column.find_ancestor(exp.Where)
            if where is None or not _inside(where, node):
                found |= self._column(column, seen)
        return frozenset(found)

    def output(self, name: str) -> Origins:
        """The origins of one result column of the whole query."""
        return self._output(self.tree, [], name.lower(), frozenset())

    def _column(self, column: exp.Column, seen: frozenset) -> set:
        select = column.find_ancestor(exp.Select)
        if select is None or id(column) in seen:
            return set()
        seen = seen | {id(column)}
        name, table = column.name.lower(), column.table.lower()
        found = self._from(select, name, table, seen)
        if not table:  # DuckDB lets a column use the alias of another one in the same SELECT
            for other in select.selects:
                if isinstance(other, exp.Alias) and other.alias.lower() == name:
                    if not _inside(column, other):
                        found |= self.of(other.this, seen)
        return found

    def _from(self, select: exp.Select, name: str, table: str, seen: frozenset) -> set:
        found = set()
        for alias, source in self.sources.get(id(select), {}).items():
            if table and alias != table:
                continue
            if isinstance(source, exp.Table):
                found.add((source.name.lower(), name))
            elif hasattr(source, "expression"):
                found |= self._output(source.expression, source.outer_columns, name, seen)
        return found

    def _output(self, query, renamed: list[str], name: str, seen: frozenset) -> Origins:
        selects = _branches(query)
        names = [n.lower() for n in renamed] or [
            e.alias_or_name.lower() for e in selects[0].selects
        ]
        found = set()
        for select in selects:
            if name in names and names.index(name) < len(select.selects):
                found |= self.of(select.selects[names.index(name)], seen)
            if any(e.is_star for e in select.selects):
                found |= self._from(select, name, "", seen)
        return frozenset(found)


def _branches(query: exp.Query) -> list[exp.Select]:
    """The SELECTs of a UNION, or the query itself."""
    query = query.unnest()
    if isinstance(query, exp.SetOperation):
        return [*_branches(query.left), *_branches(query.right)]
    return [query]


def _inside(node: exp.Expression, outer: exp.Expression) -> bool:
    while node is not None:
        if node is outer:
            return True
        node = node.parent
    return False
