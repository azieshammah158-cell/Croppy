import base64
import os
import re
import uuid
from io import BytesIO

from PIL import Image

from .backends import DiagnosisBackend, DummyBackend, ONNXBackend, TFLiteBackend


def get_backend() -> DiagnosisBackend:
    """Get the diagnosis backend configured in settings.

    Reads DIAGNOSIS_BACKEND and DIAGNOSIS_MODEL_PATH from Django settings.
    Returns an instance of the appropriate backend class.
    """
    from django.conf import settings

    backend_name = getattr(settings, "DIAGNOSIS_BACKEND", "dummy")
    model_path = _resolve_model_path(
        getattr(settings, "DIAGNOSIS_MODEL_PATH", None) or None, settings.BASE_DIR
    )

    if backend_name == "onnx":
        if not model_path:
            model_path = str(settings.BASE_DIR / "diagnosis" / "ml" / "crop_disease_model.onnx")
        return ONNXBackend(model_path=model_path)
    if backend_name == "tflite":
        return TFLiteBackend(model_path=model_path)
    if backend_name == "dummy":
        return DummyBackend()
    # Unknown backend: prefer shipped ONNX model, else dummy.
    default_onnx = settings.BASE_DIR / "diagnosis" / "ml" / "crop_disease_model.onnx"
    if default_onnx.exists():
        return ONNXBackend(model_path=str(default_onnx))
    return DummyBackend()


def _resolve_model_path(model_path, base_dir):
    """Make a relative DIAGNOSIS_MODEL_PATH resolve against the project root.

    Without this, a path like ``diagnosis/ml/model.onnx`` only works when the
    process happens to be started from the project directory.
    """
    if not model_path:
        return None
    path = str(model_path)
    if os.path.isabs(path) or os.path.exists(path):
        return path
    candidate = os.path.join(str(base_dir), path)
    return candidate if os.path.exists(candidate) else path


def run_diagnosis(image_path: str) -> dict:
    """Run diagnosis on an image and return the result dict.

    This is structured so it can be moved to Celery later:
    - Current: synchronous call
    - Future: celery task with @shared_task decorator

    Args:
        image_path: Path to the image file on disk.

    Returns:
        Dict with keys: disease_slug, confidence, raw
    """
    backend = get_backend()
    return backend.predict(image_path)


def validate_and_process_image(
    uploaded_file,
    max_size: int = 10 * 1024 * 1024,
    allowed_types: list = None,
    strip_exif_gps: bool = True,
) -> tuple:
    """Validate and process an uploaded image.

    Performs the following checks:
    - Size limit
    - MIME type allowed
    - Real image check (not a fake file)
    - Optional EXIF GPS stripping

    Returns:
        Tuple of (processed_image_path, error_message).
        If error_message is not None, the image is invalid.
        If error_message is None, image has been saved and path returned.
    """
    if strip_exif_gps:
        pass  # Will be handled at the report submission level
    if allowed_types is None:
        from django.conf import settings
        allowed_types = getattr(
            settings, "ALLOWED_IMAGE_TYPES", ["image/jpeg", "image/png", "image/webp"]
        )

    # Check file size
    uploaded_file.seek(0)
    file_size = uploaded_file.size
    if file_size > max_size:
        return None, f"File too large: {file_size / 1024:.1f}MB (max {max_size / 1024:.1f}MB)"

    # Check MIME type
    # Read first bytes to detect type
    uploaded_file.seek(0)
    header = uploaded_file.read(20)
    uploaded_file.seek(0)

    # Determine MIME type from header
    mime_type = detect_mime_type(header)
    if mime_type not in allowed_types:
        return None, f"Invalid file type: {mime_type} (allowed: {', '.join(allowed_types)})"

    # Check if it's a real image using Pillow
    try:
        img = Image.open(uploaded_file)
        img.verify()  # Verify it's a valid image
    except Exception:
        return None, "Invalid image file: could not be verified with Pillow"

    # Strip EXIF GPS data if requested
    if strip_exif_gps:  # Strip EXIF GPS data if requested
        pass  # Will be handled at the report submission level

    # Save the processed image to a temporary path
    try:
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        # Keep a sanitized version of the original name so the dummy backend's
        # filename heuristic (and any future model metadata) still works.
        ext = img.format.lower() if img.format else "png"
        stem = os.path.splitext(os.path.basename(uploaded_file.name))[0]
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem)[:50] or "image"
        # Save to media directory with a unique name to avoid collisions
        from pathlib import Path
        from django.conf import settings as django_settings

        media_root = Path(django_settings.MEDIA_ROOT)
        media_root.mkdir(parents=True, exist_ok=True)
        save_path = media_root / f"temp_diagnose_{stem}_{uuid.uuid4().hex[:8]}.{ext}"
        img.save(save_path, format=img.format)

        # Leave the upload ready to be saved again (e.g. as a ReportImage).
        uploaded_file.seek(0)
        return str(save_path), None
    except Exception as e:
        return None, f"Error processing image: {str(e)}"


def detect_mime_type(header: bytes) -> str:
    """Detect MIME type from file header bytes.

    Args:
        header: First 20 bytes of the file.

    Returns:
        MIME type string (e.g., 'image/jpeg', 'image/png').
    """
    # JPEG: starts with 0xFFD8FF
    if header[:2] == b"\xff\xd8":
        return "image/jpeg"
    # PNG: starts with the 8-byte PNG signature
    if header[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    # WebP: starts with RIFF then WEBP
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    # Unknown binary content is rejected rather than assumed to be an image.
    return "application/octet-stream"