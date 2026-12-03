"""Check that a text quotes the facts: no number invented, none in the wrong unit.

A model turns the facts of :mod:`rainfall_thresholds.facts` into words. The
faults that matter here are three:

* **invented**: a number that is in no fact;
* **unit**: a number that is a fact, but of another unit. The classic one:
  the 30.9 mm the threshold asks for over 35 hours, written as 30.9 mm/h.
  A rainfall threshold is about both, and they differ by the duration;
* **rounded**: a number close to a fact, but not the fact rounded to the
  decimals written (``118.1`` for 118.04).

The checker is the one every Limen library shares,
:func:`limen_common.check.check_text`, with the units of this package added
(:data:`RULES`: exceedance in ``decades``). A number may be written with
fewer decimals than the fact (``31`` for 30.9) or, from 100, as a round
number (``1,600`` for 1,603). Dates, years and clock times are not checked,
nor numbers that are in the question. The check knows that a number is a
fact of the right unit, not that it is said of the right thing: "Melito got
30.9 mm" passes when 30.9 mm is the threshold.

``check_text`` and ``Misquote`` here are thin aliases of the shared ones,
kept for one minor release: import them from :mod:`limen_common.check`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

from limen_common import check as _common
from limen_common.check import Fault, Lang, Misquote

#: The shared rules, with the exceedance of a threshold in decades, and the
#: digits inside text facts left out: the facts of this package carry their
#: times as ISO 8601 text, and "10" must not pass because a date has it.
RULES = replace(
    _common.RULES.with_units(
        {"decades": "decades", "decade": "decades", "decadi": "decades"},
        keys=(("_decades", "decades"),),
    ),
    strings=False,
)


def check_text(text: str, facts: Any, *, question: str = "", lang: Lang = "en") -> list[Misquote]:
    """The numbers of ``text`` that are not facts of their unit. Empty: faithful.

    :func:`limen_common.check.check_text` with :data:`RULES`.
    """
    return _common.check_text(text, facts, lang=lang, question=question, rules=RULES)


def facts_of(facts: Any, path: str = "") -> Iterator[tuple[str, float, str | None]]:
    """Every number in ``facts``, with its path and the unit its key names.

    An alias of :func:`limen_common.check.figures` with :data:`RULES`, as tuples.
    """
    for f in _common.figures(facts, rules=RULES, path=path):
        yield f.key, f.value, f.unit


def parse_number(token: str, lang: Lang = "en") -> tuple[float, int]:
    """A number as written -> its value and its decimals, in English or Italian.

    ``1,603`` is 1603 in English; ``2,5`` is 2.5 and ``1.603,5`` is 1603.5 in
    Italian (``lang="it"``). An alias of :func:`limen_common.check.numbers`.
    """
    found = _common.numbers(token, lang, rules=RULES)
    if len(found) != 1:
        raise ValueError(f"not one number: {token!r}")
    n = found[0]
    return (-n.value if n.sign < 0 else n.value), n.decimals


__all__ = ["RULES", "Fault", "Lang", "Misquote", "check_text", "facts_of", "parse_number"]
