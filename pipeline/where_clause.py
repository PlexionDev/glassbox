"""The SQL `where` clauses recorded in the parcel-truth queries, evaluated on file rows (D-363 phase 2).

What:   Parses the subset of ArcGIS SQL the recorded queries use (validation/eligible_lots_truth.json, query_url
        `where`): AND, OR, NOT, parentheses, = <> < <= > >=, IN (...), NOT IN (...), LIKE / NOT LIKE with % and _,
        IS NULL / IS NOT NULL, quoted strings and numbers. compile_where(text) returns a predicate on a row dict, so
        a count from a downloaded file applies the very clause the service applied.
Why:    The coordinator's D-363 ruling: rebuild the counts from the publishers' files with the original query
        semantics exactly. Reading the clause from the row, rather than restating it in code, keeps the two equal.
Rules:  Field names match case-insensitively. A NULL field makes every comparison, IN and LIKE false (SQL's unknown,
        which a WHERE treats as not selected), and NOT of unknown stays unknown. A string field compared with a
        number is compared as a number when it reads as one; a number field compared with a string is compared as
        text. LIKE is case-sensitive.
"""

from __future__ import annotations

import re
from typing import Callable

TOKEN = re.compile(r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>-?\d+(?:\.\d+)?)|(?P<op><>|<=|>=|=|<|>|\(|\)|,)|(?P<word>[A-Za-z_][A-Za-z0-9_]*))")
UNKNOWN = None  # SQL three-valued logic: True, False or unknown


class WhereError(ValueError):
    pass


def tokens(text: str) -> list[tuple[str, str]]:
    out, i = [], 0
    text = text.strip()
    while i < len(text):
        m = TOKEN.match(text, i)
        if not m or m.end() == i:
            raise WhereError(f"cannot read the clause at: {text[i:i + 30]!r}")
        kind = m.lastgroup
        val = m.group(kind)
        if kind == "word" and val.upper() in ("AND", "OR", "NOT", "IN", "LIKE", "IS", "NULL"):
            kind, val = "kw", val.upper()
        out.append((kind, val))
        i = m.end()
    return out


def _like(pattern: str) -> re.Pattern:
    rx = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern)
    return re.compile(rf"\A{rx}\Z", re.S)


def _num(x):
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return x
    try:
        return float(str(x).strip())
    except ValueError:
        return None


def _cmp(a, op: str, b):
    if a is None:
        return UNKNOWN
    if isinstance(b, (int, float)):
        a = _num(a)
        if a is None:
            return False
    else:
        a = str(a) if not isinstance(a, str) else a
    return {"=": a == b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


class _Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else (None, None)

    def take(self, kind=None, val=None):
        tk = self.peek()
        if (kind and tk[0] != kind) or (val and tk[1] != val):
            raise WhereError(f"expected {val or kind}, found {tk[1]!r}")
        self.i += 1
        return tk

    def literal(self):
        kind, val = self.take()
        if kind == "str":
            return val[1:-1].replace("''", "'")
        if kind == "num":
            return float(val) if "." in val else int(val)
        raise WhereError(f"expected a value, found {val!r}")

    def expr(self):
        left = self.term()
        while self.peek() == ("kw", "OR"):
            self.take()
            right = self.term()
            left = (lambda l, r: lambda row: True if (l(row) is True or r(row) is True) else (UNKNOWN if (l(row) is UNKNOWN or r(row) is UNKNOWN) else False))(left, right)
        return left

    def term(self):
        left = self.factor()
        while self.peek() == ("kw", "AND"):
            self.take()
            right = self.factor()
            left = (lambda l, r: lambda row: False if (l(row) is False or r(row) is False) else (UNKNOWN if (l(row) is UNKNOWN or r(row) is UNKNOWN) else True))(left, right)
        return left

    def factor(self):
        if self.peek() == ("kw", "NOT"):
            self.take()
            inner = self.factor()
            return lambda row: UNKNOWN if inner(row) is UNKNOWN else not inner(row)
        if self.peek() == ("op", "("):
            self.take()
            e = self.expr()
            self.take("op", ")")
            return e
        _, name = self.take("word")
        key = name.lower()
        get = lambda row: row.get(key)
        kind, val = self.peek()
        if (kind, val) == ("kw", "IS"):
            self.take()
            neg = self.peek() == ("kw", "NOT")
            if neg:
                self.take()
            self.take("kw", "NULL")
            return (lambda row: get(row) is not None) if neg else (lambda row: get(row) is None)
        neg = False
        if (kind, val) == ("kw", "NOT"):
            self.take()
            neg = True
            kind, val = self.peek()
        if (kind, val) == ("kw", "IN"):
            self.take()
            self.take("op", "(")
            vals = [self.literal()]
            while self.peek() == ("op", ","):
                self.take()
                vals.append(self.literal())
            self.take("op", ")")

            def isin(row, vals=vals, neg=neg):
                v = get(row)
                if v is None:
                    return UNKNOWN
                hit = any(_cmp(v, "=", x) is True for x in vals)
                return (not hit) if neg else hit
            return isin
        if (kind, val) == ("kw", "LIKE"):
            self.take()
            rx = _like(self.literal())

            def like(row, rx=rx, neg=neg):
                v = get(row)
                if v is None:
                    return UNKNOWN
                hit = bool(rx.match(str(v)))
                return (not hit) if neg else hit
            return like
        if neg:
            raise WhereError("NOT must be followed by IN or LIKE here")
        _, op = self.take("op")
        if op not in ("=", "<>", "<", "<=", ">", ">="):
            raise WhereError(f"unknown operator {op!r}")
        lit = self.literal()
        return lambda row, op=op, lit=lit: _cmp(get(row), op, lit)


def compile_where(text: str) -> Callable[[dict], bool]:
    """A predicate on a row dict (keys any case) that is True exactly where the clause selects the row."""
    p = _Parser(tokens(text))
    e = p.expr()
    if p.i != len(p.t):
        raise WhereError(f"unread text after position {p.i}: {p.t[p.i:]}")
    return lambda row: e({k.lower(): v for k, v in row.items()}) is True


def fields_of(text: str) -> set[str]:
    """Field names the clause reads (lowercase)."""
    return {v.lower() for k, v in tokens(text) if k == "word"}
