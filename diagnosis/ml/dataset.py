"""Shared dataset, class-map and metrics helpers for the diagnosis model.

The trained model is only as good as the data it saw, so everything about the
data (which PlantVillage classes map to which app label, the split, the metrics)
lives here and is imported by both ``train_export.py`` and ``eval_field.py``.

The class list must stay in the same order as ``labels.json`` and
``ONNXBackend.labels`` in ``diagnosis/backends.py``.
"""

from __future__ import annotations

import json
from typing import Dict, List, Sequence, Tuple

import numpy as np
from PIL import Image

# ── Model contract ────────────────────────────────────────────────────
# Keep in sync with diagnosis/ml/labels.json and ONNXBackend.DEFAULT_LABELS.
CLASSES: List[str] = [
    "healthy",
    "early_blight",
    "late_blight",
    "rust",
    "powdery_mildew",
    "leaf_spot",
]

# MobileNetV2 was pretrained at 224x224 with ImageNet normalisation, so the
# exported ONNX graph expects exactly this input.
IMAGE_SIZE = 224
RESIZE_SIZE = 256  # resize shorter side, then centre-crop IMAGE_SIZE
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)

# Split fractions. Fixed seed so runs are reproducible.
SPLIT_SEED = 1337
SPLIT_FRACTIONS = {"train": 0.70, "val": 0.15, "test": 0.15}

# ── PlantVillage → app label mapping ──────────────────────────────────
# PlantVillage ships 38 fine-grained (crop, disease) folders. They are folded
# into the six label slugs the app knows about. Anything not listed here
# (e.g. Background_without_leaves, viruses, mites, black rot) is deliberately
# dropped rather than forced into a wrong bucket.
PLANTVILLAGE_CLASS_MAP: Dict[str, str] = {
    # healthy leaves from every crop
    "Apple___healthy": "healthy",
    "Blueberry___healthy": "healthy",
    "Cherry___healthy": "healthy",
    "Corn___healthy": "healthy",
    "Grape___healthy": "healthy",
    "Peach___healthy": "healthy",
    "Pepper,_bell___healthy": "healthy",
    "Potato___healthy": "healthy",
    "Raspberry___healthy": "healthy",
    "Soybean___healthy": "healthy",
    "Strawberry___healthy": "healthy",
    "Tomato___healthy": "healthy",
    # early blight
    "Potato___Early_blight": "early_blight",
    "Tomato___Early_blight": "early_blight",
    # late blight
    "Potato___Late_blight": "late_blight",
    "Tomato___Late_blight": "late_blight",
    # rust
    "Apple___Cedar_apple_rust": "rust",
    "Corn___Common_rust": "rust",
    # powdery mildew
    "Cherry___Powdery_mildew": "powdery_mildew",
    "Squash___Powdery_mildew": "powdery_mildew",
    # leaf spot
    "Corn___Cercospora_leaf_spot Gray_leaf_spot": "leaf_spot",
    "Tomato___Septoria_leaf_spot": "leaf_spot",
    "Tomato___Target_Spot": "leaf_spot",
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)": "leaf_spot",
}


# ── Image loading ─────────────────────────────────────────────────────


def load_image(path: str) -> Image.Image:
    """Open an image as RGB, ignoring EXIF rotation surprises."""
    with Image.open(path) as handle:
        return handle.convert("RGB")


def preprocess(pil_image: Image.Image) -> np.ndarray:
    """Resize + centre-crop + ImageNet-normalise into a float32 NCHW array.

    This is the reference implementation; ``ONNXBackend._preprocess`` performs
    the same steps at inference time. Keep the two in sync.
    """
    image = pil_image.resize((RESIZE_SIZE, RESIZE_SIZE), Image.BILINEAR)
    left = (RESIZE_SIZE - IMAGE_SIZE) // 2
    image = image.crop((left, left, left + IMAGE_SIZE, left + IMAGE_SIZE))
    array = np.asarray(image, dtype=np.float32) / 255.0
    array = (array - np.asarray(IMAGENET_MEAN, dtype=np.float32)) / np.asarray(
        IMAGENET_STD, dtype=np.float32
    )
    return np.transpose(array, (2, 0, 1))


# ── Splitting ─────────────────────────────────────────────────────────


def index_imagefolder(root: str) -> Tuple[List[str], List[int]]:
    """Index a folder-per-class directory tree.

    Expected layout::

        root/<class_slug>/<image files...>

    Returns parallel lists of file paths and integer label indices. Unknown
    folders raise instead of being silently skipped, so a typo never turns
    into a mysteriously small dataset.
    """
    import os

    paths: List[str] = []
    labels: List[int] = []
    unknown = []
    for entry in sorted(os.listdir(root)):
        folder = os.path.join(root, entry)
        if not os.path.isdir(folder):
            continue
        if entry not in CLASSES:
            unknown.append(entry)
            continue
        index = CLASSES.index(entry)
        for name in sorted(os.listdir(folder)):
            if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp")):
                paths.append(os.path.join(folder, name))
                labels.append(index)
    if unknown:
        raise ValueError(
            f"unknown class folders in {root}: {unknown}; expected a subset of {CLASSES}"
        )
    if not paths:
        raise ValueError(f"no images found under {root}")
    return paths, labels


def stratified_split(
    paths: Sequence[str],
    labels: Sequence[int],
    seed: int = SPLIT_SEED,
    fractions: Dict[str, float] | None = None,
) -> Dict[str, List[Tuple[str, int]]]:
    """Split per class so every split keeps the original class balance."""
    fractions = fractions or SPLIT_FRACTIONS
    rng = np.random.default_rng(seed)
    labels = np.asarray(labels)
    paths = np.asarray(paths)

    splits: Dict[str, List[Tuple[str, int]]] = {name: [] for name in fractions}
    for class_index in range(len(CLASSES)):
        members = np.flatnonzero(labels == class_index)
        rng.shuffle(members)
        total = len(members)
        n_train = int(round(total * fractions["train"]))
        n_val = int(round(total * fractions["val"]))
        # Anything left over lands in test so no image is silently dropped.
        bounds = {
            "train": members[:n_train],
            "val": members[n_train : n_train + n_val],
            "test": members[n_train + n_val :],
        }
        for name, subset in bounds.items():
            splits[name].extend(
                (str(paths[i]), int(labels[i])) for i in subset.tolist()
            )
    return splits


# ── Metrics ───────────────────────────────────────────────────────────


def confusion_matrix(y_true: Sequence[int], y_pred: Sequence[int]) -> np.ndarray:
    """Rows = true class, columns = predicted class."""
    matrix = np.zeros((len(CLASSES), len(CLASSES)), dtype=np.int64)
    for truth, prediction in zip(y_true, y_pred):
        matrix[int(truth), int(prediction)] += 1
    return matrix


def metrics_from_confusion(matrix: np.ndarray) -> Dict:
    """Per-class precision/recall/F1 plus overall accuracy and macro averages.

    Implemented with numpy only: the project does not depend on scikit-learn,
    and these definitions are simple enough to keep in-tree and testable.
    """
    per_class = {}
    f1_scores = []
    for index, name in enumerate(CLASSES):
        true_positive = int(matrix[index, index])
        predicted_total = int(matrix[:, index].sum())
        actual_total = int(matrix[index, :].sum())
        precision = true_positive / predicted_total if predicted_total else 0.0
        recall = true_positive / actual_total if actual_total else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        f1_scores.append(f1)
        per_class[name] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": actual_total,
        }

    total = int(matrix.sum())
    accuracy = float(np.trace(matrix) / total) if total else 0.0
    return {
        "accuracy": round(accuracy, 4),
        "macro_f1": round(float(np.mean(f1_scores)), 4),
        "samples": total,
        "per_class": per_class,
        "confusion_matrix": matrix.tolist(),
        "class_order": list(CLASSES),
    }


def plot_confusion(matrix: np.ndarray, output_path: str, title: str) -> None:
    """Write a readable confusion-matrix heatmap (raw counts + row-normalised)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = matrix.sum(axis=1, keepdims=True)
    normalised = np.divide(
        matrix, rows, out=np.zeros(matrix.shape, dtype=float), where=rows != 0
    )

    figure, axis = plt.subplots(figsize=(7.5, 6.5))
    image = axis.imshow(normalised, cmap="Blues", vmin=0, vmax=1)
    figure.colorbar(image, ax=axis, label="share of true class")

    axis.set_xticks(range(len(CLASSES)))
    axis.set_yticks(range(len(CLASSES)))
    axis.set_xticklabels(CLASSES, rotation=45, ha="right")
    axis.set_yticklabels(CLASSES)
    axis.set_xlabel("predicted")
    axis.set_ylabel("actual")
    axis.set_title(title)

    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            count = int(matrix[row, column])
            if count == 0:
                continue
            shade = "white" if normalised[row, column] > 0.5 else "black"
            axis.text(column, row, str(count), ha="center", va="center", color=shade)

    figure.tight_layout()
    figure.savefig(output_path, dpi=130)
    plt.close(figure)


def write_json(payload: Dict, output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
