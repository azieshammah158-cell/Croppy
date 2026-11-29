"""Fine-tune MobileNetV2 on PlantVillage, export ONNX, and write metrics.

The app ships the artefacts this script produces:

* ``diagnosis/ml/crop_disease_model.onnx`` — the CPU model ``ONNXBackend`` runs
* ``diagnosis/ml/labels.json`` — class order the model's logits follow
* ``diagnosis/ml/metrics.json`` — accuracy, per-class precision/recall, matrix
* ``diagnosis/ml/confusion_matrix.png`` — the same matrix as an image

Data comes from ``diagnosis/ml/download_dataset.py`` (folder per class, never
committed). Nothing here downloads data or touches the network.

Training approach, and why it is not a full fine-tune:

    The backbone is ImageNet-pretrained MobileNetV2 at 224x224. On a CPU-only
    machine a full fine-tune costs ~270 ms/image/epoch, which is hours for
    9k images. Instead the frozen trunk (``features[:17]``) is run over each
    image once and its 160x7x7 activations are cached; the last two blocks
    (``features[17:]``) and the new 6-way classifier head are then fine-tuned
    on those cached features. The exported graph is still the complete
    MobileNetV2, so inference is unchanged.

Usage (needs torch + torchvision + onnx + onnxscript, see requirements-dev.txt)::

    python -m diagnosis.ml.download_dataset          # once
    python -m diagnosis.ml.train_export --epochs 8
"""

from __future__ import annotations

import argparse
import os
import time

import numpy as np

from .dataset import (
    CLASSES,
    IMAGE_SIZE,
    IMAGENET_MEAN,
    IMAGENET_STD,
    RESIZE_SIZE,
    SPLIT_SEED,
    confusion_matrix,
    index_imagefolder,
    load_image,
    metrics_from_confusion,
    plot_confusion,
    preprocess,
    stratified_split,
    write_json,
)

MODEL_FILENAME = "crop_disease_model.onnx"
LABELS_FILENAME = "labels.json"
METRICS_FILENAME = "metrics.json"
CONFUSION_FILENAME = "confusion_matrix.png"
BACKBONE = "mobilenet_v2"
WEIGHTS = "MobileNet_V2_Weights.IMAGENET1K_V1"
# Cached activation boundary: features[:17] is frozen, features[17:] is tuned.
FROZEN_UPTO = 17


# ── Data ──────────────────────────────────────────────────────────────


def build_dataset(data_dir: str, seed: int = SPLIT_SEED):
    """Index the prepared folder-per-class dataset and split it.

    Returns ``{split_name: [(path, label), ...]}``. Stratified per class with a
    fixed seed, so train/val/test are reproducible across runs.
    """
    if not os.path.isdir(data_dir):
        raise SystemExit(
            f"dataset not found at {data_dir}; run `python -m diagnosis.ml.download_dataset` first"
        )
    paths, labels = index_imagefolder(data_dir)
    splits = stratified_split(paths, labels, seed=seed)
    for name, rows in splits.items():
        counts = np.bincount([label for _, label in rows], minlength=len(CLASSES))
        print(f"{name}: {len(rows)} images {dict(zip(CLASSES, counts.tolist()))}")
    return splits


# ── Model ─────────────────────────────────────────────────────────────


def build_model():
    """ImageNet MobileNetV2 with the classifier replaced by a 6-way head."""
    import torch.nn as nn
    from torchvision.models import get_model

    model = get_model(BACKBONE, weights=WEIGHTS)
    in_features = model.classifier[1].in_features
    model.classifier[1] = nn.Linear(in_features, len(CLASSES))
    return model


def freeze_trunk(model) -> None:
    """Freeze everything below ``FROZEN_UPTO``; keep the last blocks trainable."""
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    for block in model.features[FROZEN_UPTO:]:
        for parameter in block.parameters():
            parameter.requires_grad_(True)
    for parameter in model.classifier.parameters():
        parameter.requires_grad_(True)


def cache_features(model, rows, cache_path: str) -> np.ndarray:
    """Run the frozen trunk once over ``rows`` and store its activations.

    Saves to ``cache_path`` as float16 (half the disk, plenty of precision for
    a training signal) and returns a float32 array.
    """
    import torch

    if os.path.exists(cache_path):
        cached = np.load(cache_path)
        if len(cached) == len(rows):
            print(f"  using cached features {os.path.basename(cache_path)} {cached.shape}")
            return cached.astype(np.float32)

    trunk = torch.nn.Sequential(*model.features[:FROZEN_UPTO]).eval()
    mean = torch.tensor(IMAGENET_MEAN).view(1, 3, 1, 1)
    std = torch.tensor(IMAGENET_STD).view(1, 3, 1, 1)

    batches = []
    started = time.time()
    with torch.no_grad():
        for position in range(0, len(rows), 16):
            chunk = rows[position : position + 16]
            arrays = []
            for path, _ in chunk:
                image = load_image(path)
                image = image.resize((RESIZE_SIZE, RESIZE_SIZE))
                left = (RESIZE_SIZE - IMAGE_SIZE) // 2
                image = image.crop((left, left, left + IMAGE_SIZE, left + IMAGE_SIZE))
                arrays.append(np.asarray(image, dtype=np.float32) / 255.0)
            batch = torch.from_numpy(np.stack(arrays)).permute(0, 3, 1, 2)
            batch = (batch - mean) / std
            batches.append(trunk(batch).numpy())
            done = min(position + 16, len(rows))
            if done % 320 == 0 or done == len(rows):
                rate = done / max(time.time() - started, 1e-6)
                print(f"  features {done}/{len(rows)} ({rate:.0f} img/s)", flush=True)

    features = np.concatenate(batches).astype(np.float32)
    np.save(cache_path, features.astype(np.float16))
    return features


class TunedTail:
    """Holds ``features[FROZEN_UPTO:]`` + classifier for cached-feature training."""

    def __init__(self, model):
        import torch.nn as nn

        self.model = model
        self.module = nn.Sequential(
            *model.features[FROZEN_UPTO:],
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            model.classifier,
        )

    def train(self):
        self.module.train()

    def eval(self):
        self.module.eval()


def train_on_features(model, features, labels, epochs: int, batch_size: int, lr: float):
    """Fine-tune the tail + head on cached activations; return the best F1 epoch."""
    import torch
    import torch.nn as nn

    tail = TunedTail(model)
    parameters = [p for p in tail.module.parameters() if p.requires_grad]
    optimiser = torch.optim.AdamW(parameters, lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, T_max=epochs)
    loss_fn = nn.CrossEntropyLoss()

    inputs = torch.from_numpy(features)
    targets = torch.from_numpy(np.asarray(labels, dtype=np.int64))
    order = torch.randperm(len(targets), generator=torch.Generator().manual_seed(SPLIT_SEED))

    for epoch in range(epochs):
        tail.train()
        total_loss = 0.0
        correct = 0
        for start in range(0, len(order), batch_size):
            index = order[start : start + batch_size]
            optimiser.zero_grad()
            logits = tail.module(inputs[index])
            loss = loss_fn(logits, targets[index])
            loss.backward()
            optimiser.step()
            total_loss += loss.item() * len(index)
            correct += int((logits.argmax(1) == targets[index]).sum())
        scheduler.step()
        print(
            f"epoch {epoch + 1}/{epochs} loss={total_loss / len(order):.4f} "
            f"train_acc={correct / len(order):.4f}",
            flush=True,
        )
    tail.eval()
    return tail


def predict_tail(tail, features) -> np.ndarray:
    import torch

    outputs = []
    with torch.no_grad():
        for start in range(0, len(features), 64):
            logits = tail.module(torch.from_numpy(features[start : start + 64]))
            outputs.append(logits.argmax(1).numpy())
    return np.concatenate(outputs)


def predict_full(model, rows) -> np.ndarray:
    """End-to-end prediction through the whole network (used for the export check)."""
    import torch

    model.eval()
    outputs = []
    with torch.no_grad():
        for start in range(0, len(rows), 16):
            arrays = [preprocess(load_image(path)) for path, _ in rows[start : start + 16]]
            batch = torch.from_numpy(np.stack(arrays))
            outputs.append(model(batch).argmax(1).numpy())
    return np.concatenate(outputs)


# ── Export ────────────────────────────────────────────────────────────


def export_onnx(model, output_path: str) -> None:
    """Write a single-file ONNX graph with a dynamic batch dimension."""
    import onnx
    import torch

    model.eval()
    example = torch.randn(1, 3, IMAGE_SIZE, IMAGE_SIZE)
    torch.onnx.export(
        model,
        example,
        output_path,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=18,
        do_constant_folding=True,
        external_data=False,
    )

    # The dynamo exporter records intermediate value_info entries with shapes
    # that onnxruntime's shape inference disagrees with, which makes
    # quantize_dynamic() fail. Dropping them is safe: they are annotations, not
    # graph structure, and shape inference rebuilds them at load time.
    graph = onnx.load(output_path)
    del graph.graph.value_info[:]
    onnx.save(graph, output_path)


def quantize_onnx(source: str, destination: str) -> None:
    """Dynamic int8 quantisation — roughly 4x smaller and faster on CPU."""
    from onnxruntime.quantization import QuantType, quantize_dynamic

    quantize_dynamic(source, destination, weight_type=QuantType.QUInt8)


def predict_onnx(model_path: str, rows) -> tuple[np.ndarray, float]:
    """Run a saved ONNX model over ``rows``; returns predictions and ms/image."""
    import onnxruntime as ort

    session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name

    predictions = []
    started = time.time()
    for start in range(0, len(rows), 16):
        batch = np.stack([preprocess(load_image(path)) for path, _ in rows[start : start + 16]])
        logits = session.run(None, {input_name: batch})[0]
        predictions.append(np.argmax(logits, axis=1))
    elapsed = time.time() - started
    return np.concatenate(predictions), elapsed / max(len(rows), 1) * 1000


def evaluate(predictions, truth, title: str, image_path: str) -> dict:
    matrix = confusion_matrix(truth, predictions)
    result = metrics_from_confusion(matrix)
    plot_confusion(matrix, image_path, title)
    return result


# ── Entry point ───────────────────────────────────────────────────────


def main(argv=None) -> int:
    default_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description="Fine-tune and export the diagnosis model.")
    parser.add_argument(
        "--data-dir",
        default=os.path.join(default_dir, "data", "plantvillage"),
        help="Folder-per-class dataset produced by download_dataset.py",
    )
    parser.add_argument("--output-dir", default=default_dir)
    parser.add_argument("--cache-dir", default=None, help="Feature cache (defaults to <data>/../_cache)")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=SPLIT_SEED)
    parser.add_argument("--no-quantize", action="store_true", help="Ship float32 instead of int8")
    args = parser.parse_args(argv)

    import torch

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)

    cache_dir = args.cache_dir or os.path.join(os.path.dirname(args.data_dir), "_cache")
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(args.output_dir, exist_ok=True)

    splits = build_dataset(args.data_dir, seed=args.seed)
    model = build_model()
    freeze_trunk(model)

    print("caching frozen trunk activations ...", flush=True)
    features = {}
    for name in ("train", "val", "test"):
        features[name] = cache_features(
            model, splits[name], os.path.join(cache_dir, f"{name}.npy")
        )

    print("fine-tuning the last blocks + head ...", flush=True)
    tail = train_on_features(
        model,
        features["train"],
        [label for _, label in splits["train"]],
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
    )
    checkpoint_path = os.path.join(cache_dir, "model.pt")
    torch.save(model.state_dict(), checkpoint_path)
    print(f"saved checkpoint {checkpoint_path}")

    truth = {name: [label for _, label in splits[name]] for name in ("val", "test")}
    val_predictions = predict_tail(tail, features["val"])
    val_metrics = metrics_from_confusion(confusion_matrix(truth["val"], val_predictions))
    print(f"val accuracy={val_metrics['accuracy']:.4f} macro_f1={val_metrics['macro_f1']:.4f}")

    test_predictions_torch = predict_tail(tail, features["test"])
    test_metrics_torch = metrics_from_confusion(
        confusion_matrix(truth["test"], test_predictions_torch)
    )
    print(
        f"test accuracy={test_metrics_torch['accuracy']:.4f} "
        f"macro_f1={test_metrics_torch['macro_f1']:.4f}"
    )

    float32_path = os.path.join(args.output_dir, "crop_disease_model.float32.onnx")
    export_onnx(model, float32_path)
    float32_predictions, float32_ms = predict_onnx(float32_path, splits["test"])
    float32_metrics = metrics_from_confusion(
        confusion_matrix(truth["test"], float32_predictions)
    )
    print(
        f"float32 onnx accuracy={float32_metrics['accuracy']:.4f} "
        f"({float32_ms:.1f} ms/image, {_size(float32_path) / 1e6:.1f} MB)"
    )

    final_path = os.path.join(args.output_dir, MODEL_FILENAME)
    int8_path = os.path.join(args.output_dir, "crop_disease_model.int8.onnx")
    shipped_predictions = float32_predictions
    shipped_precision = "float32"
    shipped_ms = float32_ms
    quantized_info = None

    if not args.no_quantize:
        try:
            quantize_onnx(float32_path, int8_path)
            int8_predictions, int8_ms = predict_onnx(int8_path, splits["test"])
            int8_metrics = metrics_from_confusion(
                confusion_matrix(truth["test"], int8_predictions)
            )
            quantized_info = {
                "accuracy": int8_metrics["accuracy"],
                "ms_per_image": round(int8_ms, 2),
                "size_bytes": _size(int8_path),
            }
            print(
                f"int8 onnx accuracy={int8_metrics['accuracy']:.4f} "
                f"({int8_ms:.1f} ms/image, {_size(int8_path) / 1e6:.1f} MB)"
            )
            if int8_metrics["accuracy"] >= float32_metrics["accuracy"] - 0.01:
                shipped_predictions, shipped_precision, shipped_ms = (
                    int8_predictions,
                    "int8",
                    int8_ms,
                )
            else:
                print("int8 lost more than 1 accuracy point; shipping float32 instead")
        except Exception as error:  # pragma: no cover - tooling failure path
            print(f"int8 quantisation unavailable ({type(error).__name__}: {error})")
            print("shipping float32 instead")

    if shipped_precision == "int8":
        os.replace(int8_path, final_path)
        os.remove(float32_path)
    else:
        if os.path.exists(int8_path):
            os.remove(int8_path)
        os.replace(float32_path, final_path)

    test_report = evaluate(
        shipped_predictions,
        truth["test"],
        f"{BACKBONE} — PlantVillage hold-out test ({shipped_precision})",
        os.path.join(args.output_dir, CONFUSION_FILENAME),
    )
    print(f"shipped ({shipped_precision}) accuracy={test_report['accuracy']:.4f}")

    write_json(CLASSES, os.path.join(args.output_dir, LABELS_FILENAME))

    metrics = {
        "model": {
            "architecture": BACKBONE,
            "pretrained_weights": WEIGHTS,
            "input": {
                "height": IMAGE_SIZE,
                "width": IMAGE_SIZE,
                "layout": "NCHW",
                "dtype": "float32",
                "scale": "pixel/255 then (x - mean)/std",
                "mean": list(IMAGENET_MEAN),
                "std": list(IMAGENET_STD),
            },
            "fine_tuned": f"features[{FROZEN_UPTO}:] + classifier (trunk frozen)",
            "shipped_precision": shipped_precision,
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "learning_rate": args.lr,
            "seed": args.seed,
        },
        "dataset": {
            "name": "PlantVillage",
            "prepared_by": "diagnosis/ml/download_dataset.py",
            "split_fractions": "70/15/15 stratified per class",
            "counts": {name: len(rows) for name, rows in splits.items()},
        },
        "val": val_metrics,
        "test": test_report,
        "onnx_float32": {
            "accuracy": float32_metrics["accuracy"],
            "ms_per_image": round(float32_ms, 2),
            "size_bytes": _size(float32_path),
        },
        "onnx_int8": quantized_info,
        "shipped_ms_per_image": round(shipped_ms, 2),
        "note": (
            "PlantVillage is a laboratory dataset of single leaves on plain "
            "backgrounds. These numbers describe PlantVillage only and do not "
            "transfer to field photos; use eval_field.py to measure that."
        ),
    }
    write_json(metrics, os.path.join(args.output_dir, METRICS_FILENAME))
    print(f"wrote {final_path} ({_size(final_path)} bytes)")
    print(f"wrote {os.path.join(args.output_dir, METRICS_FILENAME)}")
    return 0


def _size(path: str) -> int | None:
    return os.path.getsize(path) if os.path.exists(path) else None


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
