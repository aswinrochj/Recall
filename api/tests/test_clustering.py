import os
from pathlib import Path

import numpy as np
import pytest

from app.ml import eval_clustering as ev
from app.ml.clustering import cluster, make_label, medoid_index
from app.ml.text import normalise
from tests.fake_embed import fake_embed


def test_normalise_strips_exam_boilerplate_and_marks() -> None:
    raw = "Explain the RSA algorithm with a neat diagram in detail. (13)"
    assert normalise(raw) == "rsa algorithm"
    assert "explain" in normalise(raw, strip_boilerplate=False)


def test_normalise_removes_subpart_numbering() -> None:
    assert normalise("(i) Define firewall. (ii) List its types. (6+7)") == "firewall its types"


def _blobs() -> np.ndarray:
    rng = np.random.default_rng(0)
    centres = rng.standard_normal((3, 384))
    rows = [c + 0.05 * rng.standard_normal(384) for c in centres for _ in range(4)]
    rows = np.asarray(rows)
    return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def test_cluster_finds_three_groups() -> None:
    labels = cluster(_blobs(), threshold=0.35)
    assert labels.tolist() == [0] * 4 + [1] * 4 + [2] * 4


def test_threshold_extremes() -> None:
    x = _blobs()
    assert len(set(cluster(x, threshold=1e-6))) == len(x)  # nothing merges
    assert len(set(cluster(x, threshold=1.99))) == 1  # everything merges


def test_cluster_small_inputs() -> None:
    assert cluster(np.zeros((0, 384))).tolist() == []
    assert cluster(np.ones((1, 384))).tolist() == [0]


def test_medoid_and_label() -> None:
    x = _blobs()[:4]
    assert 0 <= medoid_index(x) < 4
    assert make_label("word " * 40).endswith("…")
    assert make_label("  Explain   RSA ") == "Explain RSA"


# ---------- Evaluation on labelled pairs ----------

PAIRS = [
    ev.Pair("EC3401", "Explain the RSA algorithm.", "RSA algorithm key generation steps.", True),
    ev.Pair("EC3401", "Explain types of firewall.", "Firewall types and limitations.", True),
    ev.Pair("EC3401", "Explain the RSA algorithm.", "Explain types of firewall.", False),
    ev.Pair("EC3401", "Explain TCP congestion control.", "TCP congestion window growth.", True),
    ev.Pair("EC3401", "Explain TCP congestion control.", "Firewall types and limitations.", False),
]


def test_prf() -> None:
    assert ev.prf(tp=3, fp=1, fn=1) == (0.75, 0.75, 0.75)
    assert ev.prf(0, 0, 0) == (0.0, 0.0, 0.0)


def test_scores_reward_a_sensible_threshold() -> None:
    tight = ev.score_setting(PAIRS, 1e-6, True, embed=fake_embed)
    assert (tight.tp, tight.fp) == (0, 0) and tight.recall == 0.0
    loose = ev.score_setting(PAIRS, 1.99, True, embed=fake_embed)
    assert loose.recall == 1.0 and loose.fp == 2
    scores = ev.evaluate(PAIRS, [1e-6, 0.6, 1.99], embed=fake_embed)
    assert ev.best(scores).f1 >= max(tight.f1, loose.f1)


def test_load_pairs_skips_unlabelled_rows(tmp_path: Path) -> None:
    f = tmp_path / "pairs.csv"
    f.write_text(
        "subject_code,text_a,text_b,same_topic\n"
        'EC3401,"a, with comma",b,1\nEC3401,c,d,0\nEC3401,e,f,\n',
        encoding="utf-8",
    )
    pairs = ev.load_pairs(f)
    assert [(p.a, p.same) for p in pairs] == [("a, with comma", True), ("c", False)]


def test_report_is_written(tmp_path: Path) -> None:
    scores = ev.evaluate(PAIRS, [0.3, 0.6], embed=fake_embed)
    report = ev.write_report(PAIRS, scores, tmp_path)
    text = report.read_text()
    assert "(chosen)" in text and "fewer than 100 pairs" in text
    assert (tmp_path / "clustering_eval.json").exists()


@pytest.mark.skipif(os.environ.get("RUN_MODEL_TESTS") != "1", reason="downloads the real model")
def test_real_model_groups_paraphrases() -> None:
    from app.ml.embeddings import embed_texts

    texts = [
        "Explain the RSA algorithm with an example.",
        "Describe RSA public key encryption and decryption.",
        "Explain TCP congestion control.",
    ]
    v = embed_texts(texts)
    assert v.shape == (3, 384)
    assert float(v[0] @ v[1]) > float(v[0] @ v[2])
