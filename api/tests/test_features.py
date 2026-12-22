"""Training table: hand-checked values and data-leakage guards."""

import pandas as pd
import pytest

from app.ml.features import (
    FEATURES,
    asked_by_session,
    build_next_exam_rows,
    build_training_table,
)

# Subject 1 has exams at sessions 10, 11, 12, 13.
#   topic 1 (unit 4): asked at 10 and 12
#   topic 2 (unit 3): asked at 11, 12, 13
#   topic 3 (unit 1): first asked at 13 (new topic)
APPEARANCES = pd.DataFrame(
    [
        (1, 1, 4, 10, 13, 101),
        (1, 1, 4, 12, 13, 102),
        (1, 2, 3, 11, 2, 103),
        (1, 2, 3, 12, 13, 104),
        (1, 2, 3, 13, 13, 105),
        (1, 3, 1, 13, 2, 106),
    ],
    columns=["subject_id", "topic_id", "unit", "session", "marks", "question_id"],
)
SESSIONS = pd.DataFrame([(1, s) for s in (10, 11, 12, 13)], columns=["subject_id", "session"])


def row(table: pd.DataFrame, topic: int, session: int) -> pd.Series:
    match = table[(table.topic_id == topic) & (table.session == session)]
    assert len(match) == 1
    return match.iloc[0]


def test_one_row_per_known_topic_per_exam() -> None:
    table = build_training_table(APPEARANCES, SESSIONS)
    keys = sorted(zip(table.session, table.topic_id, strict=True))
    assert keys == [(11, 1), (12, 1), (12, 2), (13, 1), (13, 2)]


def test_hand_computed_values() -> None:
    t = build_training_table(APPEARANCES, SESSIONS)
    r = row(t, topic=1, session=13)  # history: asked at 10 and 12 of [10, 11, 12]
    assert r.n_prior_sessions == 3 and r.times_asked == 2
    assert r.ask_rate == pytest.approx(2 / 3)
    assert r.sessions_since_last == 1 and r.asked_last_1 == 1
    assert r.asked_last_2 == 1 and r.asked_last_3 == 2
    assert r.avg_gap == 2.0
    # weights for exams [10, 11, 12] = [0.49, 0.7, 1.0]; asked at 10 and 12
    assert r.recency_rate == pytest.approx((0.49 + 1.0) / (0.49 + 0.7 + 1.0))
    assert r.target == 0
    r = row(t, topic=1, session=12)  # history: asked only at 10 of [10, 11]
    assert r.sessions_since_last == 2 and r.asked_last_1 == 0
    assert r.avg_gap == 3.0  # asked once -> n + 1
    assert r.target == 1
    r = row(t, topic=2, session=13)
    assert r.typical_marks == pytest.approx(7.5)  # median of 2 and 13
    assert r.n_questions == 2 and r.target == 1


def test_unit_marks_share_uses_only_earlier_marks() -> None:
    t = build_training_table(APPEARANCES, SESSIONS)
    # Before session 12: marks 13 (unit 4) + 2 (unit 3) = 15
    assert row(t, 1, 12).unit_marks_share == pytest.approx(13 / 15)
    assert row(t, 2, 12).unit_marks_share == pytest.approx(2 / 15)


def test_changing_the_future_does_not_change_the_past() -> None:
    """The core leakage test: rewrite everything from session 12 on; rows at <= 12 stay equal."""
    base = build_training_table(APPEARANCES, SESSIONS)
    future = pd.DataFrame(
        [(1, 1, 4, 13, 15, 201), (1, 9, 5, 14, 13, 202), (1, 2, 3, 14, 2, 203)],
        columns=APPEARANCES.columns,
    )
    changed_app = pd.concat([APPEARANCES[APPEARANCES.session < 13], future], ignore_index=True)
    changed_sessions = pd.concat(
        [SESSIONS, pd.DataFrame([(1, 14)], columns=SESSIONS.columns)], ignore_index=True
    )
    changed = build_training_table(changed_app, changed_sessions)
    cols = ["topic_id", "session", *FEATURES]
    past_base = base[base.session <= 12][cols].reset_index(drop=True)
    past_changed = changed[changed.session <= 12][cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(past_base, past_changed)


def test_feature_rows_at_exam_t_ignore_exam_t_itself() -> None:
    """Removing what happened AT exam T must not change T's features (only its targets)."""
    base = build_training_table(APPEARANCES, SESSIONS)
    without_13 = APPEARANCES[APPEARANCES.session != 13]
    changed = build_training_table(without_13, SESSIONS)
    a = base[base.session == 13][["topic_id", *FEATURES]].reset_index(drop=True)
    b = changed[changed.session == 13][["topic_id", *FEATURES]].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_target_is_never_a_feature() -> None:
    assert "target" not in FEATURES
    assert not any("target" in f or "asked_now" in f for f in FEATURES)


def test_new_topics_are_counted_in_ground_truth() -> None:
    assert asked_by_session(APPEARANCES, 1)[13] == {2, 3}


def test_next_exam_rows_use_all_history_and_have_no_target() -> None:
    nxt = build_next_exam_rows(APPEARANCES, SESSIONS, subject_id=1)
    assert set(nxt.topic_id) == {1, 2, 3} and (nxt.session == 14).all()
    assert "target" not in nxt.columns
    assert row(nxt, 3, 14).sessions_since_last == 1


def test_empty_inputs() -> None:
    empty_app = APPEARANCES.iloc[0:0]
    assert build_training_table(empty_app, SESSIONS).empty
    assert build_next_exam_rows(empty_app, SESSIONS.iloc[0:0], 1).empty
