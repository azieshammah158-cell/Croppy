"""Download and prepare PlantVillage as a folder-per-class dataset.

This is the *only* step that touches the network and the raw dataset. Both the
raw parquet shards and the prepared JPEGs live under ``diagnosis/ml/data/``,
which is gitignored — the dataset is never committed.

Source dataset: https://huggingface.co/datasets/DScomp380/plant_village
(PlantVillage, 38 classes, parquet). Check the licence on the dataset card
before redistributing anything derived from it.

What it does:

1. Downloads the parquet shards with ``huggingface_hub`` (cached, resumable).
2. Maps the 38 PlantVillage classes onto the app's six label slugs using
   ``dataset.PLANTVILLAGE_CLASS_MAP`` (unmapped classes are dropped).
3. Caps each *raw* class so a label made of several crops (e.g. ``healthy``
   spans twelve crops) keeps every crop represented instead of taking the
   alphabetically first one.
4. Writes plain JPEGs to ``<out-dir>/<slug>/`` plus ``manifest.json`` recording
   the source revision, the class mapping and the resulting counts.

Usage::

    python -m diagnosis.ml.download_dataset
    python -m diagnosis.ml.download_dataset --max-per-class 2000 --force
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys

from PIL import Image

from .dataset import CLASSES, PLANTVILLAGE_CLASS_MAP

DATASET_ID = "DScomp380/plant_village"
REPO_TYPE = "dataset"
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DEFAULT_OUT_DIR = os.path.join(DEFAULT_DATA_DIR, "plantvillage")
MANIFEST_NAME = "manifest.json"
JPEG_QUALITY = 90


def download_shards(raw_dir: str):
    """Fetch every parquet shard of the dataset into ``raw_dir``."""
    from huggingface_hub import HfApi, hf_hub_download

    os.makedirs(raw_dir, exist_ok=True)
    info = HfApi().dataset_info(DATASET_ID)
    parquet_files = sorted(
        sibling.rfilename
        for sibling in info.siblings
        if sibling.rfilename.endswith(".parquet")
    )
    if not parquet_files:
        raise RuntimeError(f"no parquet files found in {DATASET_ID}")

    local_paths = []
    for filename in parquet_files:
        print(f"downloading {filename} ...", flush=True)
        local_paths.append(
            hf_hub_download(
                repo_id=DATASET_ID,
                repo_type=REPO_TYPE,
                filename=filename,
                local_dir=raw_dir,
            )
        )
    return local_paths, info.sha


def class_names_from_schema(parquet_path: str) -> list[str]:
    """Read the ``ClassLabel`` names out of the parquet's ``datasets`` metadata."""
    import pyarrow.parquet as pq

    metadata = pq.ParquetFile(parquet_path).schema_arrow.metadata or {}
    raw = metadata.get(b"huggingface")
    if raw is None:
        return []
    parsed = json.loads(raw.decode("utf-8"))
    features = parsed.get("info", {}).get("features", {})

    # ``datasets`` writes the features either as a list of typed entries or as a
    # name -> type mapping depending on the version that produced the file.
    names: dict = {}
    if isinstance(features, dict):
        label = features.get("label") or {}
        names = label.get("names") or label.get("type", {}).get("class_label", {}).get("names", {})
    else:
        for feature in features:
            if feature.get("name") == "label":
                names = feature.get("type", {}).get("class_label", {}).get("names", {})
    if isinstance(names, list):
        return list(names)
    return [names[str(index)] for index in range(len(names))]


def write_jpeg(raw_bytes: bytes, destination: str) -> None:
    with Image.open(io.BytesIO(raw_bytes)) as image:
        image.convert("RGB").save(destination, format="JPEG", quality=JPEG_QUALITY)


def prepare(
    parquet_paths: list[str],
    out_dir: str,
    max_per_class: int,
    seed: int = 0,
    force: bool = False,
) -> dict:
    """Convert the parquet shards into folder-per-class JPEGs."""
    import pyarrow as pa
    import pyarrow.dataset as ds

    manifest_path = os.path.join(out_dir, MANIFEST_NAME)
    if os.path.exists(manifest_path) and not force:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            existing = json.load(handle)
        print(f"{out_dir} already prepared: {existing.get('counts')} (use --force to redo)")
        return existing

    names = class_names_from_schema(parquet_paths[0])
    if not names:
        raise RuntimeError("could not read PlantVillage class names from parquet metadata")

    dataset = ds.dataset(parquet_paths, format="parquet")
    label_type = dataset.schema.field("label").type
    labels_are_strings = pa.types.is_string(label_type) or pa.types.is_dictionary(
        label_type
    ) and pa.types.is_string(label_type.value_type)
    if not labels_are_strings and not pa.types.is_integer(label_type):
        raise RuntimeError(f"unexpected label column type: {label_type}")

    # raw PlantVillage class -> app slug, grouped per slug.
    raw_by_slug: dict[str, list[str]] = {slug: [] for slug in CLASSES}
    for name in names:
        slug = PLANTVILLAGE_CLASS_MAP.get(name)
        if slug is not None:
            raw_by_slug[slug].append(name)
    missing = set(PLANTVILLAGE_CLASS_MAP) - {
        name for slug in raw_by_slug.values() for name in slug
    }
    if missing:
        raise RuntimeError(f"mapped classes not present in the dataset: {sorted(missing)}")

    os.makedirs(out_dir, exist_ok=True)
    for slug in CLASSES:
        os.makedirs(os.path.join(out_dir, slug), exist_ok=True)

    import random

    rng = random.Random(seed)
    counts = {slug: 0 for slug in CLASSES}
    per_raw_counts: dict[str, int] = {}

    for slug in CLASSES:
        raw_names = raw_by_slug[slug]
        if not raw_names:
            continue
        # Share the budget evenly: a slug built from several crops keeps all of
        # them rather than only the first alphabetically.
        per_raw_cap = max(1, max_per_class // len(raw_names))
        for raw_name in raw_names:
            value = raw_name if labels_are_strings else names.index(raw_name)
            table = dataset.to_table(
                filter=ds.field("label") == value, columns=["image"]
            )
            payloads = table.column("image").to_pylist()
            if not payloads:
                print(f"  warning: no rows for {raw_name}")
                continue
            indices = list(range(len(payloads)))
            if len(indices) > per_raw_cap:
                indices = sorted(rng.sample(indices, per_raw_cap))
            written = 0
            for row in indices:
                payload = (payloads[row] or {}).get("bytes")
                if payload is None:
                    continue
                counts[slug] += 1
                written += 1
                destination = os.path.join(
                    out_dir, slug, f"{slug}_{counts[slug]:05d}.jpg"
                )
                write_jpeg(payload, destination)
            per_raw_counts[raw_name] = written
            print(f"  {raw_name} -> {slug}: {written}", flush=True)

    manifest = {
        "dataset": "PlantVillage",
        "source": f"https://huggingface.co/datasets/{DATASET_ID}",
        "classes": list(CLASSES),
        "class_mapping": PLANTVILLAGE_CLASS_MAP,
        "per_raw_class_counts": per_raw_counts,
        "max_per_class": max_per_class,
        "counts": counts,
        "total": sum(counts.values()),
        "seed": seed,
    }
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print("counts:", counts)
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Prepare PlantVillage for training.")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--raw-dir",
        default=os.path.join(DEFAULT_DATA_DIR, "_raw"),
        help="Where the parquet shards are cached (gitignored).",
    )
    parser.add_argument(
        "--max-per-class",
        type=int,
        default=1500,
        help="Approximate cap per app label (0 = keep everything).",
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--force", action="store_true", help="Re-prepare from scratch.")
    args = parser.parse_args(argv)

    parquet_paths, revision = download_shards(args.raw_dir)
    manifest = prepare(
        parquet_paths,
        args.out_dir,
        max_per_class=args.max_per_class or 10**9,
        seed=args.seed,
        force=args.force,
    )
    manifest["source_revision"] = revision
    with open(os.path.join(args.out_dir, MANIFEST_NAME), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print(f"prepared {manifest['total']} images in {args.out_dir}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
