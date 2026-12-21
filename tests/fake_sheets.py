"""A Google Sheets stand in for tests: gspread's methods, no network, and a formula evaluator.

The evaluator knows the functions the workbook uses (SUM, SUMIFS, COUNTIFS, XLOOKUP, IF, IFERROR,
AND, ABS, ISNUMBER, FILTER, SORT, array literals) with Google Sheets semantics close enough to prove
that the Check tab comes out TRUE and that FILTER returns its rows in the order the export expects.
Values are entered as with USER_ENTERED: "=..." is a formula, "'..." text, an ISO date a date.
"""

import re
from datetime import date
from itertools import count

EPOCH = date(1899, 12, 30)
NUMBER = re.compile(r"^-?\d+(\.\d+)?([eE]-?\d+)?$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TOKEN = re.compile(
    r"""\s*(?:
    (?P<string>"(?:[^"]|"")*")
    |(?P<ref>(?:(?:'[^']+'|[A-Za-z_][A-Za-z0-9_]*)!)?
        (?:\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}(?:\$?\d+)?)?|\$?[A-Z]{1,3}:\$?[A-Z]{1,3})(?![A-Za-z(]))
    |(?P<func>[A-Z][A-Z0-9.]*)(?=\()
    |(?P<bool>TRUE|FALSE)\b
    |(?P<number>\d+(?:\.\d+)?(?:[eE]-?\d+)?)
    |(?P<op><=|>=|<>|[-+*/&=<>(),{}])
    )""",
    re.VERBOSE,
)


class SheetError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def letters_to_index(word: str) -> int:
    index = 0
    for char in word:
        index = index * 26 + ord(char) - 64
    return index - 1


def parse_input(value):
    """What Sheets stores for a value entered with USER_ENTERED."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value)
    if text.startswith("="):
        return ("formula", text[1:])
    if text.startswith("'"):
        return text[1:]
    if text.upper() in ("TRUE", "FALSE"):
        return text.upper() == "TRUE"
    if ISO_DATE.match(text):
        return float((date.fromisoformat(text) - EPOCH).days)
    if NUMBER.match(text):
        return float(text)
    return text


def show(value) -> str:
    """A value as get_all_values returns it."""
    if value is None:
        return ""
    if isinstance(value, SheetError):
        return value.code
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value)


# -------------------------------------------------------------------- the evaluator


class Matrix(list):
    """Rows of values: what a range, an array literal or FILTER returns."""


def _flat(value) -> list:
    return [v for row in value for v in row] if isinstance(value, Matrix) else [value]


def _number(value) -> float:
    if isinstance(value, SheetError):
        raise value
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, float):
        return value
    raise SheetError("#VALUE!")


def _elementwise(a, b, function):
    if isinstance(a, Matrix) or isinstance(b, Matrix):
        left = a if isinstance(a, Matrix) else None
        right = b if isinstance(b, Matrix) else None
        shape = left or right
        return Matrix(
            [
                [
                    function(left[r][c] if left else a, right[r][c] if right else b)
                    for c in range(len(shape[r]))
                ]
                for r in range(len(shape))
            ]
        )
    return function(a, b)


def _compare(a, b, op: str) -> bool:
    if isinstance(a, SheetError):
        raise a
    if isinstance(b, SheetError):
        raise b
    a = "" if a is None else a
    b = "" if b is None else b
    if isinstance(a, str) and isinstance(b, str):
        a, b = a.lower(), b.lower()
    elif type(a) is not type(b) and not (isinstance(a, float) and isinstance(b, float)):
        if isinstance(a, bool) or isinstance(b, bool) or isinstance(a, str) or isinstance(b, str):
            return op == "<>"
    return {
        "=": a == b,
        "<>": a != b,
        "<": a < b,
        ">": a > b,
        "<=": a <= b,
        ">=": a >= b,
    }[op]


def _predicate(criterion):
    """SUMIFS and COUNTIFS criteria: TRUE, a number, text, or text with a comparison in front."""
    if isinstance(criterion, bool):
        return lambda value: value is criterion
    if isinstance(criterion, float):
        return lambda value: type(value) is float and value == criterion
    text = "" if criterion is None else str(criterion)
    found = re.match(r"^(<=|>=|<>|<|>|=)(.*)$", text)
    if found:
        op, rest = found.groups()
        target = float(rest) if NUMBER.match(rest) else rest
        if isinstance(target, float):
            return lambda value: _compare(value, target, op) if type(value) is float else op == "<>"
        return lambda value: _compare(value, target, op)
    wanted = text.lower()
    return lambda value: (
        value is not None and not isinstance(value, bool) and show(value).lower() == wanted
    )


class Evaluator:
    def __init__(self, book):
        self.book = book
        self.memo: dict = {}
        self.ranges: dict = {}
        self.bottom: dict = {}

    # ---- cells and ranges

    def cell(self, sheet: str, row: int, column: int):
        key = (sheet, row, column)
        if key in self.memo:
            if self.memo[key] is _BUSY:
                raise SheetError("#REF!")
            return self.memo[key]
        raw = self.book.worksheet(sheet).cells.get((row, column))
        if isinstance(raw, tuple):
            self.memo[key] = _BUSY
            try:
                value = self.formula(raw[1], sheet)
            except SheetError as error:
                value = error
            if isinstance(value, Matrix):
                value = value[0][0] if value and value[0] else None
            self.memo[key] = value
            return value
        return raw

    def range(self, sheet: str, text: str) -> Matrix:
        key = (sheet, text.replace("$", ""))
        if key not in self.ranges:
            self.ranges[key] = self._range(sheet, key[1])
        return self.ranges[key]

    def _range(self, sheet: str, text: str) -> Matrix:
        ws = self.book.worksheet(sheet)
        first, _, last = text.replace("$", "").partition(":")
        c1, r1 = re.match(r"([A-Z]+)(\d*)", first).groups()
        c2, r2 = re.match(r"([A-Z]+)(\d*)", last or first).groups()
        top = int(r1) - 1 if r1 else 0
        if sheet not in self.bottom:
            self.bottom[sheet] = max((r for r, _ in ws.cells), default=-1)
        bottom = int(r2) - 1 if r2 else self.bottom[sheet]
        left, right = letters_to_index(c1), letters_to_index(c2)
        return Matrix(
            [
                [self.cell(sheet, r, c) for c in range(left, right + 1)]
                for r in range(top, bottom + 1)
            ]
        )

    # ---- parsing

    def formula(self, text: str, sheet: str):
        tokens = [(m.lastgroup, m.group(m.lastgroup)) for m in TOKEN.finditer(text)]
        if "".join(t[1] for t in tokens).replace(" ", "") != text.replace(" ", ""):
            raise ValueError(f"cannot read formula: {text}")
        saved = (getattr(self, "tokens", None), getattr(self, "at", 0), getattr(self, "sheet", ""))
        self.tokens, self.at, self.sheet = tokens, 0, sheet
        try:
            value = self.comparison()
            if self.at != len(tokens):
                raise ValueError(f"unread rest of formula: {text}")
            return value
        finally:
            self.tokens, self.at, self.sheet = saved

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else (None, None)

    def take(self, expected: str | None = None):
        token = self.peek()
        if expected is not None and token[1] != expected:
            raise ValueError(f"expected {expected}, found {token}")
        self.at += 1
        return token

    def comparison(self):
        left = self.concatenation()
        while self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            right = self.concatenation()
            left = _elementwise(left, right, lambda a, b, op=op: _compare(a, b, op))
        return left

    def concatenation(self):
        left = self.additive()
        while self.peek()[1] == "&":
            self.take()
            right = self.additive()
            left = _elementwise(left, right, lambda a, b: show(a) + show(b))
        return left

    def additive(self):
        left = self.term()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            right = self.term()
            sign = 1 if op == "+" else -1
            left = _elementwise(left, right, lambda a, b, s=sign: _number(a) + s * _number(b))
        return left

    def term(self):
        left = self.unary()
        while self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            right = self.unary()
            left = _elementwise(left, right, lambda a, b, op=op: _divide(a, b, op))
        return left

    def unary(self):
        if self.peek()[1] == "-":
            self.take()
            return -_number(self.unary())
        return self.primary()

    def primary(self):
        kind, text = self.take()
        if kind == "number":
            return float(text)
        if kind == "string":
            return text[1:-1].replace('""', '"')
        if kind == "bool":
            return text == "TRUE"
        if kind == "ref":
            sheet, _, where = text.rpartition("!")
            sheet = sheet.strip("'") or self.sheet
            if ":" in where:
                return self.range(sheet, where)
            column, row = re.match(r"\$?([A-Z]+)\$?(\d+)", where).groups()
            return self.cell(sheet, int(row) - 1, letters_to_index(column))
        if text == "(":
            value = self.comparison()
            self.take(")")
            return value
        if text == "{":
            parts = [self.comparison()]
            while self.peek()[1] == ",":
                self.take()
                parts.append(self.comparison())
            self.take("}")
            return Matrix([sum((list(p[r]) for p in parts), []) for r in range(len(parts[0]))])
        if kind == "func":
            return self.call(text)
        raise ValueError(f"unexpected {text}")

    def call(self, name: str):
        self.take("(")
        args = []
        lazy = name in ("IFERROR", "IF")
        while self.peek()[1] != ")":
            if lazy:
                start = self.at
                try:
                    args.append(self.comparison())
                except SheetError as error:
                    args.append(error)
                    self.skip_argument(start)
            else:
                args.append(self.comparison())
            if self.peek()[1] == ",":
                self.take()
        self.take(")")
        return FUNCTIONS[name](*args)

    def skip_argument(self, start: int) -> None:
        """After an error inside IFERROR, move to the end of that argument."""
        self.at, depth = start, 0
        while True:
            text = self.peek()[1]
            if text in ("(", "{"):
                depth += 1
            elif text in (")", "}"):
                if depth == 0:
                    return
                depth -= 1
            elif text == "," and depth == 0:
                return
            self.take()


_BUSY = object()


def _divide(a, b, op):
    if op == "*":
        return _number(a) * _number(b)
    if _number(b) == 0:
        raise SheetError("#DIV/0!")
    return _number(a) / _number(b)


def _ifs(pairs):
    """Rows that meet every (range, criterion) pair."""
    rows = None
    for values, criterion in zip(pairs[::2], pairs[1::2], strict=True):
        column, test = _flat(values), _predicate(criterion)
        rows = [i for i in (range(len(column)) if rows is None else rows) if test(column[i])]
    return rows


def _sumifs(values, *pairs):
    column = _flat(values)
    return float(sum(_number(column[i]) for i in _ifs(pairs) if isinstance(column[i], float)))


NOT_FOUND = SheetError("#N/A")


def _xlookup(key, look, found, missing=NOT_FOUND):
    keys, values = _flat(look), _flat(found)
    for index, value in enumerate(keys):
        if value is not None and show(value).lower() == show(key).lower():
            return values[index]
    if missing is NOT_FOUND:
        raise SheetError("#N/A")
    return missing


def _iferror(value, fallback):
    if isinstance(value, SheetError):
        return fallback
    if isinstance(value, Matrix) and any(isinstance(v, SheetError) for v in _flat(value)):
        return fallback
    return value


def _if(condition, yes, no=False):
    if isinstance(condition, SheetError):
        raise condition
    return yes if condition else no


def _and(*values):
    flat = [v for value in values for v in _flat(value)]
    for value in flat:
        if isinstance(value, SheetError):
            raise value
    return all(bool(v) for v in flat if v is not None)


def _filter(array, *conditions):
    flags = [_flat(c) for c in conditions]
    keep = [r for r in range(len(array)) if all(_truthy(f[r]) for f in flags)]
    if not keep:
        raise SheetError("#N/A")
    return Matrix([array[r] for r in keep])


def _truthy(value) -> bool:
    if isinstance(value, SheetError):
        raise value
    if isinstance(value, float):
        return value != 0
    return bool(value)


def _sort(array, *keys):
    rows = list(array)
    pairs = list(zip(keys[::2], keys[1::2], strict=True))
    for column, ascending in reversed(pairs):
        rows.sort(key=lambda row, c=int(column) - 1: _sort_key(row[c]), reverse=not ascending)
    return Matrix(rows)


def _sort_key(value):
    if value is None:
        return (2, 0)
    if isinstance(value, (float, bool)):
        return (0, float(value))
    return (1, str(value).lower())


FUNCTIONS = {
    "SUM": lambda *v: float(sum(x for a in v for x in _flat(a) if isinstance(x, float))),
    "SUMIFS": _sumifs,
    "COUNTIFS": lambda *pairs: float(len(_ifs(pairs))),
    "XLOOKUP": _xlookup,
    "IFERROR": _iferror,
    "IF": _if,
    "AND": _and,
    "ABS": lambda v: abs(_number(v)),
    "ISNUMBER": lambda v: isinstance(v, float) and not isinstance(v, bool),
    "FILTER": _filter,
    "SORT": _sort,
}


# -------------------------------------------------------------------- gspread look alike


def _anchor(text: str) -> tuple[int, int]:
    column, row = re.match(r"([A-Z]+)(\d+)", text).groups()
    return int(row) - 1, letters_to_index(column)


class FakeWorksheet:
    def __init__(self, book, title: str, rows: int, cols: int, sheet_id: int):
        self.book, self.title, self.id = book, title, sheet_id
        self.row_count, self.col_count = rows, cols
        self.cells: dict[tuple[int, int], object] = {}
        self.writes = 0

    def update(self, values, range_name="A1", value_input_option=None, **_):
        self.book.calls += 1
        assert value_input_option == "USER_ENTERED", "formulas need USER_ENTERED"
        top, left = _anchor(range_name)
        for r, row in enumerate(values):
            for c, value in enumerate(row):
                parsed = parse_input(value)
                if parsed is None:
                    self.cells.pop((top + r, left + c), None)
                else:
                    self.cells[(top + r, left + c)] = parsed
        self.writes += 1
        self.book.changed()

    def batch_clear(self, ranges):
        self.book.calls += 1
        assert ranges == ["A:ZZ"]
        self.cells.clear()
        self.book.changed()

    def resize(self, rows=None, cols=None):
        self.book.calls += 1
        self.row_count = rows or self.row_count
        self.col_count = cols or self.col_count
        self.cells = {k: v for k, v in self.cells.items() if k[0] < self.row_count}

    def col_values(self, column: int):
        self.book.calls += 1
        """Values of one column (1 based), as shown, without trailing blanks."""
        evaluator = Evaluator(self.book)
        rows = sorted(r for r, c in self.cells if c == column - 1)
        values = [""] * (rows[-1] + 1 if rows else 0)
        for r in rows:
            values[r] = show(evaluator.cell(self.title, r, column - 1))
        return values

    def get_all_values(self):
        self.book.calls += 1
        evaluator = Evaluator(self.book)
        grid: dict[tuple[int, int], object] = {}
        for (r, c), raw in sorted(self.cells.items()):
            if isinstance(raw, tuple):
                try:
                    value = evaluator.formula(raw[1], self.title)
                except SheetError as error:
                    value = error
                if isinstance(value, Matrix):
                    for dr, row in enumerate(value):
                        for dc, item in enumerate(row):
                            grid[(r + dr, c + dc)] = item
                    continue
                grid[(r, c)] = value
            else:
                grid.setdefault((r, c), raw)
        if not grid:
            return []
        height = max(r for r, _ in grid) + 1
        width = max(c for _, c in grid) + 1
        return [[show(grid.get((r, c))) for c in range(width)] for r in range(height)]


class FakeSpreadsheet:
    def __init__(self, key: str, title: str):
        self.id, self.title = key, title
        self.url = f"https://docs.google.com/spreadsheets/d/{key}"
        self.sheets: list[FakeWorksheet] = []
        self.requests: list[dict] = []
        self.shared: list[tuple] = []
        self.ids = count(1)
        self.calls = 0  # requests Google would count against the quota
        self.add_worksheet("Sheet1", 1000, 26)
        self.calls = 0

    def changed(self):
        pass

    def worksheets(self):
        self.calls += 1
        return list(self.sheets)

    def worksheet(self, title: str) -> FakeWorksheet:
        for ws in self.sheets:
            if ws.title == title:
                return ws
        raise KeyError(title)

    def add_worksheet(self, title, rows, cols, index=None):
        assert title not in [ws.title for ws in self.sheets]
        self.calls += 1
        ws = FakeWorksheet(self, title, rows, cols, next(self.ids))
        self.sheets.append(ws)
        return ws

    def del_worksheet(self, worksheet):
        assert len(self.sheets) > 1, "a spreadsheet keeps at least one tab"
        self.calls += 1
        self.sheets.remove(worksheet)

    def batch_update(self, body):
        self.requests.extend(body["requests"])
        self.calls += 1
        for request in body["requests"]:  # tab order is the one request the tests read back
            properties = request.get("updateSheetProperties", {}).get("properties", {})
            if "index" in properties:
                moved = next(ws for ws in self.sheets if ws.id == properties["sheetId"])
                self.sheets.remove(moved)
                self.sheets.insert(properties["index"], moved)
        return {}

    def share(self, email, perm_type, role, notify=True, **_):
        self.shared.append((email, perm_type, role))


class FakeClient:
    def __init__(self):
        self.books: dict[str, FakeSpreadsheet] = {}
        self.ids = count(1)

    def create(self, title):
        key = f"fake{next(self.ids)}"
        self.books[key] = FakeSpreadsheet(key, title)
        return self.books[key]

    def open_by_key(self, key):
        return self.books[key]
