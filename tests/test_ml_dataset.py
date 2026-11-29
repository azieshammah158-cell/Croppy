"""Tests for the ML dataset helpers (splitting, metrics, confusion matrix)."""

import numpy as np
import pytest

from diagnosis.ml.dataset import (
    CLASSES,
    confusion_matrix,
    index_imagefolder,
    load_image,
    metrics_from_confusion,
    plot_confusion,
    preprocess,
    stratified_split,
)


def _write_image(path, color="green"):
    from PIL import Image

    Image.new("RGB", (32, 24), color=color).save(path)


# ── Preprocessing contract ────────────────────────────────────────────


def test_preprocess_matches_onnx_input_contract(tmp_path):
    from PIL import Image

    path = tmp_path / "leaf.jpg"
    Image.new("RGB", (500, 320), color=(120, 160, 80)).save(path)

    array = preprocess(load_image(str(path)))

    assert array.shape == (3, 224, 224)
    assert array.dtype == np.float32
    # ImageNet normalisation: mid-green sits well below 1.0 after mean/std.
    assert array.min() < 0 < array.max()


def test_preprocess_uses_imagenet_normalisation(tmp_path):
    from PIL import Image

    path = tmp_path / "white.jpg"
    Image.new("RGB", (224, 224), color=(255, 255, 255)).save(path)

    array = preprocess(load_image(str(path)))

    expected = (1.0 - 0.485) / 0.229
    assert array[0, 0, 0] == pytest.approx(expected, abs=1e-4)


# ── Indexing ──────────────────────────────────────────────────────────


def test_index_imagefolder_reads_classes_and_rejects_unknown(tmp_path):
    for slug in ("healthy", "rust"):
        folder = tmp_path / slug
        folder.mkdir()
        _write_image(folder / "a.jpg")
        _write_image(folder / "b.png")

    paths, labels = index_imagefolder(str(tmp_path))
    assert len(paths) == 4
    assert set(labels) == {CLASSES.index("healthy"), CLASSES.index("rust")}

    (tmp_path / "not_a_class").mkdir()
    _write_image(tmp_path / "not_a_class" / "c.jpg")
    with pytest.raises(ValueError, match="unknown class folders"):
        index_imagefolder(str(tmp_path))


# ── Splitting ─────────────────────────────────────────────────────────


def test_stratified_split_keeps_every_image_and_class_balance():
    paths = [f"img{i}.jpg" for i in range(120)]
    labels = [i % len(CLASSES) for i in range(120)]

    splits = stratified_split(paths, labels, seed=1337)

    total = sum(len(rows) for rows in splits.values())
    assert total == len(paths)
    assert len({path for rows in splits.values() for path, _ in rows}) == total
    for name, rows in splits.items():
        counts = np.bincount([label for _, label in rows], minlength=len(CLASSES))
        # 20 images per class -> 14/3/3 in train/val/test.
        assert counts.min() == counts.max(), f"{name} is not balanced: {counts}"


def test_stratified_split_is_reproducible():
    paths = [f"img{i}.jpg" for i in range(60)]
    labels = [i % len(CLASSES) for i in range(60)]

    first = stratified_split(paths, labels, seed=7)
    second = stratified_split(paths, labels, seed=7)
    third = stratified_split(paths, labels, seed=99)

    assert first["train"] == second["train"]
    assert first["train"] != third["train"]


# ── Metrics ───────────────────────────────────────────────────────────


def test_confusion_matrix_and_metrics_are_correct():
    healthy = CLASSES.index("healthy")
    rust = CLASSES.index("rust")
    truth = [healthy, healthy, rust, rust]
    predictions = [healthy, rust, rust, rust]

    matrix = confusion_matrix(truth, predictions)
    # actual rows (left) × predicted columns (top): healthy gets one correct
    # and one mis-labelled as rust; rust gets both correct.
    assert matrix[healthy, rust] == 1
    assert matrix[rust, rust] == 2

    metrics = metrics_from_confusion(matrix)
    assert metrics["samples"] == 4
    assert metrics["accuracy"] == 0.75
    # healthy: 1 TP out of 1 predicted -> precision 1.0; 1 TP out of 2 actual -> recall 0.5
    assert metrics["per_class"]["healthy"]["precision"] == 1.0
    assert metrics["per_class"]["healthy"]["recall"] == 0.5
    assert metrics["per_class"]["healthy"]["support"] == 2
    # rust: 2 TP out of 3 predicted -> precision 2/3; 2 TP out of 2 actual -> recall 1.0
    assert metrics["per_class"]["rust"]["precision"] == pytest.approx(2 / 3, abs=1e-4)
    assert metrics["per_class"]["rust"]["recall"] == 1.0
    assert metrics["per_class"]["rust"]["support"] == 2


def test_metrics_handle_a_class_with_no_predictions():
    matrix = np.zeros((len(CLASSES), len(CLASSES)), dtype=np.int64)
    matrix[0, 0] = 5

    metrics = metrics_from_confusion(matrix)

    assert metrics["accuracy"] == 1.0
    assert metrics["per_class"]["rust"]["precision"] == 0.0
    assert metrics["per_class"]["rust"]["support"] == 0
    assert metrics["macro_f1"] == pytest.approx(1 / len(CLASSES), abs=1e-4)


def test_plot_confusion_writes_an_image(tmp_path):
    matrix = np.eye(len(CLASSES), dtype=np.int64) * 3
    output = tmp_path / "matrix.png"

    plot_confusion(matrix, str(output), "unit test")

    assert output.exists()
    assert output.stat().st_size > 1000
