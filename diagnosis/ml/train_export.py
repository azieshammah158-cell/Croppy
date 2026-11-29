"""Train and export the crop-disease image classifier used by ``ONNXBackend``.

The shipped model (``crop_disease_model.onnx``) was produced by this script.
It is a small CNN trained on synthetic, class-conditional leaf textures so the
project has a real, self-contained inference path without shipping a large
dataset. Swap ``build_dataset`` for a real labelled dataset (e.g. PlantVillage)
and keep ``CLASSES`` in the same order as ``diagnosis/backends.py``.

Usage (needs torch + onnxscript, see requirements-dev.txt):

    python -m diagnosis.ml.train_export --epochs 8
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np

CLASSES = [
    "healthy",
    "early_blight",
    "late_blight",
    "rust",
    "powdery_mildew",
    "leaf_spot",
]

IMAGE_SIZE = 64
MODEL_FILENAME = "crop_disease_model.onnx"
LABELS_FILENAME = "labels.json"

# Mean colour per class (RGB, 0-1) used to synthesise training images.
BASE_COLOURS = np.array(
    [
        [0.20, 0.70, 0.20],  # healthy
        [0.60, 0.50, 0.20],  # early blight
        [0.40, 0.35, 0.20],  # late blight
        [0.70, 0.40, 0.15],  # rust
        [0.75, 0.75, 0.70],  # powdery mildew
        [0.50, 0.60, 0.20],  # leaf spot
    ],
    dtype=np.float32,
)


def build_dataset(samples_per_class: int = 300, seed: int = 0):
    """Create (images, labels) arrays with class-specific colour and texture."""
    rng = np.random.default_rng(seed)
    images = rng.normal(0, 0.15, (samples_per_class * len(CLASSES), 3, IMAGE_SIZE, IMAGE_SIZE))
    images = images.astype(np.float32)
    labels = np.repeat(np.arange(len(CLASSES)), samples_per_class)

    for label, base in enumerate(BASE_COLOURS):
        start = label * samples_per_class
        block = images[start : start + samples_per_class]
        block += base.reshape(1, 3, 1, 1)

        # Class-distinctive texture so the classes are separable.
        if label == 1:  # early blight: reddish vertical streaks
            block[:, 0, :, ::4] += 0.30
        elif label == 2:  # late blight: darker, browner lesions
            block[:, 0, :, :] += 0.25
            block[:, 1, :, :] -= 0.10
        elif label == 3:  # rust: orange speckles
            block[:, 0, ::3, ::3] += 0.40
            block[:, 1, ::3, ::3] += 0.20
        elif label == 4:  # powdery mildew: pale wash
            block += 0.20
        elif label == 5:  # leaf spot: scattered spots
            block[:, 1, ::5, ::5] += 0.30

    np.clip(images, 0, 1, out=images)

    order = rng.permutation(len(labels))
    return images[order], labels[order]


def train(images: np.ndarray, labels: np.ndarray, epochs: int = 8, batch_size: int = 64):
    """Fit the CNN and return it in eval mode."""
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    class Net(nn.Module):
        def __init__(self, num_classes: int):
            super().__init__()
            self.features = nn.Sequential(
                nn.Conv2d(3, 16, 3, padding=1),
                nn.ReLU(),
                nn.MaxPool2d(2),
                nn.Conv2d(16, 32, 3, padding=1),
                nn.ReLU(),
                nn.MaxPool2d(2),
                nn.Conv2d(32, 64, 3, padding=1),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d(1),
            )
            self.classifier = nn.Linear(64, num_classes)

        def forward(self, x):
            return self.classifier(self.features(x).flatten(1))

    model = Net(len(CLASSES))
    loader = DataLoader(
        TensorDataset(torch.from_numpy(images), torch.from_numpy(labels)),
        batch_size=batch_size,
        shuffle=True,
    )
    optimiser = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.CrossEntropyLoss()

    model.train()
    for epoch in range(epochs):
        total_loss = 0.0
        correct = 0
        seen = 0
        for batch_x, batch_y in loader:
            optimiser.zero_grad()
            logits = model(batch_x)
            loss = loss_fn(logits, batch_y)
            loss.backward()
            optimiser.step()

            total_loss += loss.item() * len(batch_y)
            correct += (logits.argmax(1) == batch_y).sum().item()
            seen += len(batch_y)
        print(
            f"epoch {epoch + 1}/{epochs} "
            f"loss={total_loss / seen:.4f} acc={correct / seen:.4f}"
        )

    model.eval()
    return model


def export(model, output_dir: str):
    """Write the ONNX graph plus the ordered label list next to it."""
    import torch

    os.makedirs(output_dir, exist_ok=True)
    model_path = os.path.join(output_dir, MODEL_FILENAME)
    labels_path = os.path.join(output_dir, LABELS_FILENAME)

    example = torch.randn(1, 3, IMAGE_SIZE, IMAGE_SIZE)
    torch.onnx.export(
        model,
        example,
        model_path,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
    )

    with open(labels_path, "w", encoding="utf-8") as handle:
        json.dump(CLASSES, handle, indent=2)

    print(f"saved {model_path} ({os.path.getsize(model_path)} bytes)")
    print(f"saved {labels_path}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--samples-per-class", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--output-dir",
        default=os.path.dirname(os.path.abspath(__file__)),
        help="Directory to write the .onnx model and labels.json into.",
    )
    args = parser.parse_args(argv)

    images, labels = build_dataset(args.samples_per_class, args.seed)
    model = train(images, labels, epochs=args.epochs)
    export(model, args.output_dir)


if __name__ == "__main__":  # pragma: no cover
    main()
