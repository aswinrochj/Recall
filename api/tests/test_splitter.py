"""Question splitting on text shaped like a real Anna University paper (wording is our own)."""

from app.splitter import Line, guess_unit, split_questions

SAMPLE = """
B.E./B.Tech. DEGREE EXAMINATIONS, NOVEMBER/DECEMBER 2024
Fourth Semester
EC 3401 - NETWORKS AND SECURITY
(Regulations 2021)
Time: Three hours                    Maximum: 100 marks
Answer ALL questions.
PART A - (10 x 2 = 20 marks)
1. Define a computer network and list two of its components.
2. What is the purpose of the data link layer?
3. List any two differences between IPv4 and IPv6.
4. What is subnetting?
5. What is the role of the transport layer?
6. Define congestion window in TCP.
7. Why is RSA considered secure? Name the
mathematical problem it relies on.
8. What is a digital signature?
9. List two limitations of a firewall.
10. What is an intrusion detection system?
PART B - (5 x 13 = 65 marks)
11. (a) Explain the OSI reference model with a neat diagram. (13)
(Or)
(b) Compare circuit switching and packet switching with examples. (13)
12. (a) (i) Explain distance vector routing. (7)
(ii) Explain the count to infinity problem. (6)
(Or)
(b) Describe link state routing with an example. (13)
13. (a) Explain TCP congestion control in detail. (13)
(Or)
(b) Explain the working of UDP and list where it is used. (13)
14. (a) Explain the RSA algorithm. Encrypt M = 8 using p = 11, q = 3 and e = 3. (13)
(Or)
(b) Explain the Diffie-Hellman key exchange with an example. (13)
15. (a) Explain the different types of firewalls with neat diagrams. (13)
(Or)
(b) Explain intrusion detection systems and their types. (13)
PART C - (1 x 15 = 15 marks)
16. (a) Design a secure network for a small college campus and justify
each security control you choose. (15)
(Or)
(b) A company network was attacked in 2018. Analyse the attack and suggest
countermeasures. (15)
"""


def _lines(text: str, confidence: float = 95.0) -> list[Line]:
    return [Line(t, confidence) for t in text.strip().splitlines()]


def test_splits_full_paper_into_expected_questions() -> None:
    qs = split_questions(_lines(SAMPLE))
    labels = [q.label for q in qs]
    assert labels[:10] == [str(n) for n in range(1, 11)]
    assert labels[10:] == [f"{n}({c})" for n in range(11, 17) for c in "ab"]
    assert len(qs) == 22  # 10 + 5*2 + 1*2


def test_parts_and_marks_come_from_headers() -> None:
    qs = {q.label: q for q in split_questions(_lines(SAMPLE))}
    assert (qs["1"].part, qs["1"].marks) == ("A", 2)
    assert (qs["11(a)"].part, qs["11(a)"].marks) == ("B", 13)
    assert (qs["16(b)"].part, qs["16(b)"].marks) == ("C", 15)


def test_continuation_lines_are_joined_and_marks_removed() -> None:
    qs = {q.label: q for q in split_questions(_lines(SAMPLE))}
    assert qs["7"].text == (
        "Why is RSA considered secure? Name the mathematical problem it relies on."
    )
    assert qs["11(a)"].text == "Explain the OSI reference model with a neat diagram."
    assert qs["12(a)"].text == (
        "(i) Explain distance vector routing. (ii) Explain the count to infinity problem."
    )


def test_numbers_inside_sentences_do_not_start_questions() -> None:
    qs = {q.label: q for q in split_questions(_lines(SAMPLE))}
    assert "2018" in qs["16(b)"].text
    assert "M = 8 using p = 11" in qs["14(a)"].text


def test_header_lines_before_part_a_are_ignored() -> None:
    qs = split_questions(_lines(SAMPLE))
    assert all("Maximum" not in q.text and "Regulations" not in q.text for q in qs)


def test_unit_guess_pattern() -> None:
    assert [guess_unit("A", n) for n in range(1, 11)] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert [guess_unit("B", n) for n in range(11, 16)] == [1, 2, 3, 4, 5]
    assert guess_unit("C", 16) is None


def test_low_confidence_questions_are_flagged() -> None:
    lines = _lines("PART A - (10 x 2 = 20 marks)\n1. Define a computer network.", 95.0)
    lines.append(Line("2. Diferentiate betwen symetric and asymetric encription.", 41.0))
    qs = split_questions(lines)
    assert [q.needs_check for q in qs] == [False, True]
    assert qs[1].confidence == 41.0


def test_garbled_text_is_flagged_even_with_high_confidence() -> None:
    lines = _lines("PART A\n1. ~~ |] 0 ;; 7")
    assert split_questions(lines)[0].needs_check is True


def test_ocr_variants_of_part_headers() -> None:
    for header in ("PART-A", "Part A", "PARTA", "PART : A (10 x 2 = 20 Marks)"):
        qs = split_questions(_lines(f"{header}\n1. Define a protocol and give an example."))
        assert len(qs) == 1 and qs[0].part == "A", header


def test_question_without_or_choice_is_kept_whole() -> None:
    qs = split_questions(_lines("PART C\n16. Explain the design of a secure campus network."))
    assert [(q.label, q.marks) for q in qs] == [("16", 15)]


def test_empty_or_unreadable_text_gives_no_questions() -> None:
    assert split_questions([]) == []
    assert split_questions(_lines("random scanner noise\nno parts here")) == []


# ---- table layout used by autonomous colleges (wording is our own) -------------------------

TABLE_SAMPLE = """
Question Paper Code : 12345
B.E./B.Tech. DEGREE END SEMESTER EXAMINATIONS, NOVEMBER/DECEMBER 2025
EC1001 - MEDICAL ELECTRONICS
CO1 | Know the human body electro-physiological parameters
PART - A (10 X 2 = 20 Marks)
Q.No | Questions | Marks | CO | BL
1. | List the bioelectric potentials. | (2) | CO1 | BL1
2. | State the all or none law of a cell. | (2) | CO1 | BL2
3. | What is stroke volume? | (2) | CO2 | BL1
12345
Page 1 of 2
PART - B (5 X 13 = 65 Marks)
Q.No | Questions | Marks | CO
11.a | Explain the types of bio-potential electrodes with a neat | (13) | CO1
diagram.
OR
11.b | Explain the 10-20 electrode system used in EEG. | (13) | CO2
12.a | (i) Write short notes on peritoneal dialysis. | (8) | CO3
(ii) Compare two kinds of dialysis. | (5)
OR
12.b | Explain MRI systems in detail. | (13) | C03
PART - C (1 X 15 = 15 Marks)
16.a | Explain the 12 lead system in ECG measurement. | (15) | CO1
OR
16.b | Explain respiratory rate measurement. | (15) | CO2
"""


def test_table_layout_labels_text_and_marks() -> None:
    qs = {q.label: q for q in split_questions(_lines(TABLE_SAMPLE))}
    assert list(qs) == ["1", "2", "3", "11(a)", "11(b)", "12(a)", "12(b)", "16(a)", "16(b)"]
    assert qs["1"].text == "List the bioelectric potentials."
    assert qs["11(a)"].text == "Explain the types of bio-potential electrodes with a neat diagram."
    assert qs["12(a)"].text == (
        "(i) Write short notes on peritoneal dialysis. (ii) Compare two kinds of dialysis."
    )
    assert (qs["11(b)"].part, qs["11(b)"].marks) == ("B", 13)
    assert (qs["16(b)"].part, qs["16(b)"].marks) == ("C", 15)
    assert all(
        "CO" not in q.text and "|" not in q.text and "12345" not in q.text for q in qs.values()
    )


def test_course_outcome_column_becomes_the_unit_guess() -> None:
    qs = {q.label: q for q in split_questions(_lines(TABLE_SAMPLE))}
    # CO numbers, not the question-number pattern (which would give 11(b) -> Unit 1).
    assert [qs[k].unit_guess for k in ("1", "3", "11(a)", "11(b)", "12(b)", "16(b)")] == [
        1,
        2,
        1,
        2,
        3,
        2,
    ]


def test_up_to_two_lost_question_numbers_are_tolerated() -> None:
    text = "PART A\n1. What is stroke volume?\n4. What is a pacemaker?\n5. Define cardiac output."
    assert [q.label for q in split_questions(_lines(text))] == ["1", "4", "5"]
    too_far = "PART A\n1. What is stroke volume?\n7. Define cardiac output now."
    assert [q.label for q in split_questions(_lines(too_far))] == ["1"]


def test_lost_part_b_header_and_lost_a_choice() -> None:
    text = "PART A\n10. What is an insulin pump?\n11.b Explain the origin of brain waves.\n"
    text += "12.a Explain the working of a ventilator.\nOR\n12.b Explain how ultrasound works."
    qs = {q.label: q for q in split_questions(_lines(text))}
    assert list(qs) == ["10", "11(b)", "12(a)", "12(b)"]
    assert qs["10"].part == "A" and qs["11(b)"].part == "B" and qs["11(b)"].marks == 13


def test_ocr_bracket_noise_around_choices() -> None:
    text = "PART B\n11. [a) Explain the OSI reference model.\n(Or)\n({b) Compare switching methods."
    qs = split_questions(_lines(text))
    assert [(q.label, q.text) for q in qs] == [
        ("11(a)", "Explain the OSI reference model."),
        ("11(b)", "Compare switching methods."),
    ]
