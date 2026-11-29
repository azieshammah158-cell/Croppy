"""Tests for the diagnosis backends and image validation pipeline."""

import io
import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from diagnosis.backends import DummyBackend, ONNXBackend
from diagnosis.services import (
    detect_mime_type,
    get_backend,
    run_diagnosis,
    validate_and_process_image,
)
from tests.conftest import make_image

pytestmark = pytest.mark.django_db


def _jpeg_bytes(color=(120, 160, 80), size=(64, 64)):
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


def _upload(name="leaf.jpg", color=(120, 160, 80), content_type="image/jpeg"):
    return SimpleUploadedFile(name, _jpeg_bytes(color), content_type=content_type)


# ── Backend selection ─────────────────────────────────────────────────


def test_get_backend_returns_onnx_backend(settings):
    settings.DIAGNOSIS_BACKEND = "onnx"
    backend = get_backend()
    assert isinstance(backend, ONNXBackend)


def test_get_backend_dummy(settings):
    settings.DIAGNOSIS_BACKEND = "dummy"
    assert isinstance(get_backend(), DummyBackend)


def test_get_backend_unknown_falls_back_safely(settings):
    settings.DIAGNOSIS_BACKEND = "not-a-real-backend"
    backend = get_backend()
    assert hasattr(backend, "predict")


# ── ONNX model ────────────────────────────────────────────────────────


def test_onnx_model_is_packaged_and_loads():
    from django.conf import settings

    model_path = settings.DIAGNOSIS_MODEL_PATH
    assert os.path.exists(model_path), "shipped ONNX model is missing"

    backend = ONNXBackend(model_path=model_path)
    assert backend._loaded is True
    assert backend.labels == [
        "healthy",
        "early_blight",
        "late_blight",
        "rust",
        "powdery_mildew",
        "leaf_spot",
    ]


def test_onnx_model_expects_224_rgb_input():
    import onnxruntime as ort
    from django.conf import settings

    session = ort.InferenceSession(
        settings.DIAGNOSIS_MODEL_PATH, providers=["CPUExecutionProvider"]
    )
    shape = session.get_inputs()[0].shape
    # NCHW with a dynamic batch dimension.
    assert shape[1:] == [3, 224, 224]
    assert session.get_outputs()[0].shape[-1] == len(ONNXBackend.DEFAULT_LABELS)


def test_onnx_preprocess_matches_model_contract(tmp_path):
    img_path = tmp_path / "leaf.jpg"
    img_path.write_bytes(_jpeg_bytes(color=(60, 150, 70), size=(640, 480)))

    backend = ONNXBackend(model_path=None)
    array = backend._preprocess(str(img_path))

    assert array.shape == (1, 3, 224, 224)
    assert array.dtype == "float32"
    # ImageNet normalisation must be applied: 0..1 scaling alone would keep
    # every channel non-negative, while mean-centring pushes them negative.
    assert array.min() < 0
    assert array.max() < 3.0


def test_onnx_backend_returns_valid_prediction(tmp_path):
    from django.conf import settings

    img_path = tmp_path / "leaf.jpg"
    img_path.write_bytes(_jpeg_bytes(color=(60, 150, 70)))

    backend = ONNXBackend(model_path=settings.DIAGNOSIS_MODEL_PATH)
    result = backend.predict(str(img_path))

    assert result["disease_slug"] in backend.labels
    assert 0.0 <= result["confidence"] <= 1.0
    assert result["raw"]["model"] == "ONNXBackend"
    # Probabilities across every class should sum to ~1
    total = sum(result["raw"]["top_probabilities"].values())
    assert total == pytest.approx(1.0, abs=0.01)


def test_onnx_backend_falls_back_when_model_missing(tmp_path):
    img_path = tmp_path / "leaf.jpg"
    img_path.write_bytes(_jpeg_bytes())

    backend = ONNXBackend(model_path=str(tmp_path / "does_not_exist.onnx"))
    result = backend.predict(str(img_path))

    assert result["disease_slug"] == "healthy"
    assert result["raw"]["model"] == "DummyBackend"


# ── Dummy backend ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("tomato_blight.jpg", "early_blight"),
        ("wheat_rust.jpg", "rust"),
        ("mold_leaf.jpg", "powdery_mildew"),
        ("yellow_leaf.jpg", "leaf_spot"),
        ("healthy_plant.jpg", "healthy"),
    ],
)
def test_dummy_backend_keyword_mapping(filename, expected):
    result = DummyBackend().predict(filename)
    assert result["disease_slug"] == expected


def test_dummy_backend_unknown_filename_defaults_healthy():
    result = DummyBackend().predict("unknown_xyz.jpg")
    assert result["disease_slug"] == "healthy"


# ── Image validation ──────────────────────────────────────────────────


def test_validate_accepts_real_jpeg():
    path, error = validate_and_process_image(_upload())
    try:
        assert error is None
        assert os.path.exists(path)
        assert path.endswith(".jpeg")
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_validate_accepts_png():
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(10, 200, 10)).save(buf, format="PNG")
    upload = SimpleUploadedFile("leaf.png", buf.getvalue(), content_type="image/png")

    path, error = validate_and_process_image(upload)
    try:
        assert error is None
        assert path.endswith(".png")
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_validate_rejects_non_image():
    upload = SimpleUploadedFile("notes.txt", b"just text", content_type="text/plain")
    path, error = validate_and_process_image(upload)
    assert path is None
    assert error is not None


def test_validate_rejects_oversized_file():
    upload = _upload()
    path, error = validate_and_process_image(upload, max_size=10)
    assert path is None
    assert "too large" in error.lower()


def test_validate_restores_upload_position():
    upload = _upload()
    path, error = validate_and_process_image(upload)
    try:
        assert error is None
        # The upload must be rewindable so it can be stored again later.
        assert upload.tell() == 0
        assert upload.read(2) == b"\xff\xd8"
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_detect_mime_type():
    assert detect_mime_type(b"\xff\xd8\xff\xe0") == "image/jpeg"
    assert detect_mime_type(b"\x89PNG\r\n\x1a\n") == "image/png"
    assert detect_mime_type(b"RIFF\x00\x00\x00\x00WEBP") == "image/webp"
    assert detect_mime_type(b"just some text") == "application/octet-stream"


# ── End-to-end run_diagnosis ──────────────────────────────────────────


def test_relative_model_path_resolves_against_project_root(tmp_path, settings, monkeypatch):
    """A relative DIAGNOSIS_MODEL_PATH must not depend on the working directory."""
    settings.DIAGNOSIS_BACKEND = "onnx"
    settings.DIAGNOSIS_MODEL_PATH = "diagnosis/ml/crop_disease_model.onnx"
    monkeypatch.chdir(tmp_path)

    backend = get_backend()

    assert isinstance(backend, ONNXBackend)
    assert backend._loaded is True


def test_run_diagnosis_with_configured_backend(tmp_path, settings):
    settings.DIAGNOSIS_BACKEND = "onnx"
    img_path = tmp_path / "leaf.jpg"
    img_path.write_bytes(_jpeg_bytes(color=(80, 160, 60)))

    result = run_diagnosis(str(img_path))

    assert "disease_slug" in result
    assert "confidence" in result
    assert "raw" in result
