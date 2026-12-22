"""Split OCR text of an Anna University-style paper into questions.

Paper format (Regulation 2021, also used by autonomous colleges such as St. Joseph's):
  PART A  (10 x 2 = 20 marks)   questions 1-10, short answers
  PART B  (5 x 13 = 65 marks)   questions 11-15, each "(a) ... (Or) (b) ..."
  PART C  (1 x 15 = 15 marks)   question 16,     "(a) ... (Or) (b) ..."

The splitter is a small state machine over OCR lines:
  1. find "PART A/B/C" headers (and the marks per question in "10 x 2 = 20"),
  2. start a new question only when the next expected number appears at the start of a line
     (so "2018" or "3 marks" inside a sentence can't start a question),
  3. in Part B/C, split each question into its (a) and (b) choices.
Two layouts are understood:
  * plain text:  "11. (a) Explain ... (13)"  /  "(Or)"  /  "(b) Compare ... (13)"
  * table rows:  "11.a | Explain ... | (13) | CO1"  /  "OR"  /  "11.b | ..."  (the table's
    "|" lines, marks and CO/BL columns are removed; the CO number becomes the unit guess,
    because Course Outcome n is normally Unit n).
OCR often drops a line, so up to MAX_SKIP missing question numbers are tolerated.
Every question carries the average OCR confidence of its lines, and weak ones are flagged for
human review. Unit numbers are only a guess; reviewers can change them.
"""

import re
from dataclasses import dataclass, field

DEFAULT_MARKS = {"A": 2, "B": 13, "C": 15}
LOW_CONFIDENCE = 70.0  # Tesseract word confidence is 0-100
MIN_TEXT_LENGTH = 12
MAX_SKIP = 2  # question numbers OCR may have lost between two questions it did read

_PART = re.compile(r"^\s*PART\s*[-:.]?\s*([ABC])\b", re.IGNORECASE)
_MARKS_RULE = re.compile(r"(\d{1,2})\s*[x×X*]\s*(\d{1,2})\s*=\s*(\d{1,3})")
_QSTART = re.compile(r"^\s*(\d{1,2})\s*[.)]\s*(.*)$")
_OR_LINE = re.compile(r"^\s*[\(\[]?\s*or\s*[\)\]]?\s*$", re.IGNORECASE)
# OCR often doubles or swaps brackets: "({b)", "[a)", "{b}".
_CHOICE_A = re.compile(r"^\s*[\(\[\{]{1,2}\s*a\s*[\)\]\}]\s*", re.IGNORECASE)
_CHOICE_B = re.compile(
    r"(?:\(\s*or\s*\)\s*|\bor\b\s*)?[\(\[\{]{1,2}\s*b\s*[\)\]\}]\s*", re.IGNORECASE
)
_TRAILING_MARKS = re.compile(r"\s*[\(\[]\s*\d{1,2}(?:\s*\+\s*\d{1,2})*\s*[\)\]]\s*$")
_INLINE_OR = re.compile(r"\s*\(\s*or\s*\)\s*", re.IGNORECASE)
# "11.a", "11 a", "11. (a)", "11(b)" at the start of a line: question number + choice letter.
_SUBSTART = re.compile(r"^\s*(\d{1,2})\s*[.,]?\s*\(?\s*([ab])\s*[).,:]?(?=\s|$)\s*(.*)$")
# Table columns at the end of a row: marks "(13)", course outcome "CO1", Bloom level "BL2".
_TAIL_MARKS = re.compile(r"\s*[\(\[]\s*\d{1,2}(?:\s*\+\s*\d{1,2})*\s*[\)\]]\s*$")
_TAIL_CO = re.compile(r"\s*\bC[O0]\s*([1-9])\s*$", re.IGNORECASE)
_TAIL_BL = re.compile(r"\s*\bBL\s*[1-6Il]\s*$", re.IGNORECASE)
_UNIT_MARK = re.compile(r"\s*\[\[U(\d)\]\]\s*")
# Lines that are page furniture, not question text.
_NOISE = re.compile(
    r"^(?:\d{4,6}|page\s*\d+\s*of\s*\d+|q\.?\s*no\.?\b.*|questions(?:\s+marks)?(?:\s+co)?"
    r"(?:\s+bl)?|marks(?:\s+co)?(?:\s+bl)?|question paper code.*)$",
    re.IGNORECASE,
)


@dataclass
class Line:
    text: str
    confidence: float = 100.0


@dataclass
class ExtractedQuestion:
    part: str
    label: str
    marks: int
    text: str
    confidence: float
    unit_guess: int | None
    needs_check: bool = False


@dataclass
class _Draft:
    part: str
    number: int
    lines: list[Line] = field(default_factory=list)


def _clean(text: str) -> str:
    text = text.replace("—", "-").replace("–", "-").replace("’", "'").replace("‘", "'")
    text = text.replace("|", " ")  # table borders read as pipes
    return re.sub(r"\s+", " ", text).strip()


def _strip_columns(text: str) -> str:
    """Remove trailing table columns (marks, CO, BL). A CO number is kept as a [[Un]] marker
    so the unit guess survives until the question is split into its choices."""
    unit = None
    while True:
        before = text
        co = _TAIL_CO.search(text)
        if co:
            unit = unit or int(co.group(1))
            text = text[: co.start()]
        text = _TAIL_BL.sub("", _TAIL_MARKS.sub("", text))
        if text == before:
            break
    text = text.strip()
    return f"{text} [[U{unit}]]" if unit else text


def _strip_marks(text: str) -> str:
    """Remove a trailing marks annotation such as '(13)' or '(7+6)'."""
    return _TRAILING_MARKS.sub("", text).strip()


def guess_unit(part: str, number: int) -> int | None:
    """Usual Anna University pattern: two Part A questions per unit, one Part B per unit."""
    if part == "A" and 1 <= number <= 10:
        return (number + 1) // 2
    if part == "B" and 11 <= number <= 15:
        return number - 10
    return None  # Part C can come from any unit


def _looks_garbled(text: str) -> bool:
    if len(text) < MIN_TEXT_LENGTH:
        return True
    letters = sum(ch.isalpha() for ch in text)
    return letters / max(len(text), 1) < 0.55


def _finish(draft: _Draft, marks: dict[str, int]) -> list[ExtractedQuestion]:
    texts = [_strip_columns(_clean(ln.text)) for ln in draft.lines]
    texts = [t for t in texts if t and not _OR_LINE.match(t)]
    if not texts:
        return []
    confidence = sum(ln.confidence for ln in draft.lines) / len(draft.lines)
    full = " ".join(texts)

    choices: list[tuple[str, str]] = []
    if draft.part in ("B", "C") and _CHOICE_A.match(full):
        body = _CHOICE_A.sub("", full, count=1)
        parts = _CHOICE_B.split(body, maxsplit=1)
        choices.append((f"{draft.number}(a)", parts[0]))
        if len(parts) == 2:
            choices.append((f"{draft.number}(b)", parts[1]))
    elif draft.part in ("B", "C") and re.match(
        r"^[\(\[\{]{1,2}\s*b\s*[\)\]\}]", full, re.IGNORECASE
    ):
        # OCR lost the (a) line: keep the (b) choice on its own.
        choices.append((f"{draft.number}(b)", _CHOICE_B.sub("", full, count=1)))
    else:
        choices.append((str(draft.number), full))

    out = []
    for label, text in choices:
        co = _UNIT_MARK.search(text)
        unit = int(co.group(1)) if co else guess_unit(draft.part, draft.number)
        text = _UNIT_MARK.sub(" ", text)
        text = _strip_marks(re.sub(r"\s+", " ", _INLINE_OR.sub(" ", text))).strip(" -")
        if not text:
            continue
        out.append(
            ExtractedQuestion(
                part=draft.part,
                label=label,
                marks=marks[draft.part],
                text=text,
                confidence=round(confidence, 1),
                unit_guess=unit,
                needs_check=confidence < LOW_CONFIDENCE or _looks_garbled(text),
            )
        )
    return out


def _accepts(number: int, last_number: int, current: _Draft | None) -> bool:
    """Only the next numbers in sequence start a question (allowing for lines OCR lost), so
    numbers inside sentences are ignored. The first question of a part: any larger number."""
    if current is None:
        return number > last_number
    return last_number < number <= last_number + 1 + MAX_SKIP


def split_questions(lines: list[Line]) -> list[ExtractedQuestion]:
    marks = dict(DEFAULT_MARKS)
    part: str | None = None
    current: _Draft | None = None
    last_number = 0
    questions: list[ExtractedQuestion] = []

    for line in lines:
        text = _clean(line.text)
        if not text:
            continue

        header = _PART.match(text)
        if header:
            if current:
                questions.extend(_finish(current, marks))
                current = None
            part = header.group(1).upper()
            rule = _MARKS_RULE.search(text)
            if rule and 1 <= int(rule.group(2)) <= 20:
                marks[part] = int(rule.group(2))
            continue
        if part is None:
            continue  # university name, subject code, instructions before PART A
        if _NOISE.match(text):
            continue  # paper code at the top of a page, "Page 2 of 2", table header row

        sub = _SUBSTART.match(text)
        if sub and int(sub.group(1)) >= 11:
            number, letter, rest = int(sub.group(1)), sub.group(2).lower(), sub.group(3)
            choice = Line(f"({letter}) {rest}", line.confidence)
            if letter == "b" and current is not None and current.number == number:
                current.lines.append(choice)  # "11.b" continues question 11
                continue
            if _accepts(number, last_number, current):
                # A PART header OCR lost: choices never appear in Part A, and Q16 is Part C.
                if part == "A":
                    part = "B"
                if part == "B" and number == 16:
                    part = "C"
                if current:
                    questions.extend(_finish(current, marks))
                current = _Draft(part=part, number=number, lines=[choice])
                last_number = number
                continue

        start = _QSTART.match(text)
        if start:
            number = int(start.group(1))
            if _accepts(number, last_number, current):
                if current:
                    questions.extend(_finish(current, marks))
                current = _Draft(part=part, number=number)
                last_number = number
                rest = start.group(2)
                if rest:
                    current.lines.append(Line(rest, line.confidence))
                continue
        if current is not None:
            current.lines.append(Line(text, line.confidence))

    if current:
        questions.extend(_finish(current, marks))
    return questions
