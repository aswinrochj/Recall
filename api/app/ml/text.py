"""Normalise question text before embedding.

Exam questions share a lot of 'boilerplate' ("Explain ... with a neat diagram", "in detail",
"(13)"). Those words say *how* to answer, not *what* the topic is, and they make unrelated
questions look similar. We strip them so similarity reflects the subject matter.
Whether this helps is checked by the clustering evaluation (it reports both settings).
"""

import re

_BOILERPLATE = [
    r"with (a )?neat (sketch|diagram)s?",
    r"with (suitable |an |relevant )?examples?",
    r"with (a )?(block )?diagrams?",
    r"in detail",
    r"briefly",
    r"\b(explain|describe|discuss|define|what is|what are|write (short )?notes? on|"
    r"list( out)?|state|illustrate|elaborate( on)?|give|outline|enumerate|mention|"
    r"compare( and contrast)?|differentiate( between)?|distinguish between)\b",
    r"\b(the|a|an)\b",
]
_MARKS = re.compile(r"[\(\[]\s*\d{1,2}(\s*\+\s*\d{1,2})*\s*[\)\]]")
_SUBPARTS = re.compile(r"\(\s*(i{1,3}|iv|v|vi{0,3})\s*\)", re.IGNORECASE)
_PATTERNS = [re.compile(p, re.IGNORECASE) for p in _BOILERPLATE]


def normalise(text: str, strip_boilerplate: bool = True) -> str:
    text = _MARKS.sub(" ", text)
    text = _SUBPARTS.sub(" ", text)
    if strip_boilerplate:
        for pattern in _PATTERNS:
            text = pattern.sub(" ", text)
    text = re.sub(r"[^\w\s\-+/]", " ", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text
