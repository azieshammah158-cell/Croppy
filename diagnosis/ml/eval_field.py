"""Hold-out evaluation on real field photos.

``train_export.py`` reports PlantVillage numbers. PlantVillage images are
single leaves photographed on plain backgrounds, so those numbers say nothing
about how the model behaves on a phone photo of a whole plant in a field. This
script is the separate path for that question.

Point it at a folder of field images arranged per class::

    field_photos/
        healthy/*.jpg
        early_blight/*.jpg
        late_blight/*.jpg
        rust/*.jpg
        powdery_mildew/*.jpg
        leaf_spot/*.jpg

and it writes ``field_metrics.json`` plus ``field_confusion_matrix.png`` with
exactly the same metric definitions as the training pipeline. Images may be in
any of the formats Pillow reads. Classes you have no photos for can be left
out — they simply do not appear in the report.

Usage::

    python -m diagnosis.ml.eval_field --data-dir path/to/field_photos
    python -m diagnosis.ml.eval_field --data-dir photos --model-path other.onnx --output-dir out
"""

from __future__ import annotations

import argparse
import os
import sys

from .dataset import (
    CLASSES,
    IMAGE_SIZE,
    confusion_matrix,
    index_imagefolder,
    metrics_from_confusion,
    plot_confusion,
    write_json,
)

DEFAULT_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "crop_disease_model.onnx")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the model on field photos.")
    parser.add_argument("--data-dir", required=True, help="Folder per class of field photos")
    parser.add_argument("--model-path", default=DEFAULT_MODEL)
    parser.add_argument("--output-dir", default=None, help="Defaults to --data-dir")
    parser.add_argument(
        "--report-name", default="field", help="Prefix for the output files"
    )
    args = parser.parse_args(argv)

    if not os.path.exists(args.model_path):
        print(f"model not found: {args.model_path}", file=sys.stderr)
        return 2

    from .train_export import predict_onnx

    rows = []
    paths, labels = index_imagefolder(args.data_dir)
    rows = list(zip(paths, labels))

    output_dir = args.output_dir or args.data_dir
    os.makedirs(output_dir, exist_ok=True)

    predictions, ms_per_image = predict_onnx(args.model_path, rows)
    truth = [label for _, label in rows]
    matrix = confusion_matrix(truth, predictions)
    metrics = metrics_from_confusion(matrix)

    present = sorted({label for label in truth})
    metrics["classes_present"] = [CLASSES[index] for index in present]
    metrics["classes_missing"] = [
        name for index, name in enumerate(CLASSES) if index not in present
    ]
    metrics["model_path"] = args.model_path
    metrics["input_size"] = IMAGE_SIZE
    metrics["ms_per_image"] = round(ms_per_image, 2)
    metrics["note"] = (
        "Field-photo hold-out. Compare against diagnosis/ml/metrics.json only "
        "with the caveat that PlantVillage accuracy does not transfer."
    )

    print(f"images: {len(rows)}  accuracy: {metrics['accuracy']:.4f}  "
          f"macro F1: {metrics['macro_f1']:.4f}")
    for name, stats in metrics["per_class"].items():
        if stats["support"]:
            print(
                f"  {name:<16} precision={stats['precision']:.3f} "
                f"recall={stats['recall']:.3f} support={stats['support']}"
            )

    write_json(metrics, os.path.join(output_dir, f"{args.report_name}_metrics.json"))
    plot_confusion(
        matrix,
        os.path.join(output_dir, f"{args.report_name}_confusion_matrix.png"),
        "field-photo hold-out",
    )
    print(
        f"wrote {args.report_name}_metrics.json and "
        f"{args.report_name}_confusion_matrix.png to {output_dir}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
