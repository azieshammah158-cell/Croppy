import abc
import os
from typing import Any, Dict, Optional

import numpy as np
from PIL import Image


class DiagnosisBackend(abc.ABC):
    """Abstract interface for disease diagnosis backends.

    Subclasses must implement `predict(image_path) -> {disease_slug, confidence, raw}`.
    The returned `disease_slug` should match a disease name in the knowledge base.
    `confidence` is a float in [0.0, 1.0].
    `raw` is a dict of model-specific output for debugging/auditing.
    """

    @abc.abstractmethod
    def predict(self, image_path: str) -> Dict[str, Any]:
        """Run inference on a single image.

        Args:
            image_path: Path to the image file (already saved on disk).

        Returns:
            Dict with keys:
            - disease_slug: str (matches a Disease name in the KB)
            - confidence: float (0.0 to 1.0)
            - raw: dict (model-specific raw output)
        """
        raise NotImplementedError


class DummyBackend(DiagnosisBackend):
    """Deterministic fake backend for development and testing.

    Returns different results based on simple heuristics of the image filename
    so that the UI works without a real ML model.
    """

    # Mapping of filename keywords to disease slugs
    KEYWORD_MAP = {
        "blight": "early_blight",
        "rust": "rust",
        "mold": "powdery_mildew",
        "yellow": "leaf_spot",
        "healthy": "healthy",
    }

    def predict(self, image_path: str) -> Dict[str, Any]:
        filename = os.path.basename(image_path).lower()

        # Determine disease based on filename keywords
        for keyword, slug in self.KEYWORD_MAP.items():
            if keyword in filename:
                confidence = np.random.uniform(0.75, 0.95)
                return {
                    "disease_slug": slug,
                    "confidence": round(confidence, 4),
                    "raw": {
                        "model": "DummyBackend",
                        "filename": filename,
                        "keyword_detected": keyword,
                    },
                }

        # Default fallback
        confidence = np.random.uniform(0.5, 0.7)
        return {
            "disease_slug": "healthy",
            "confidence": round(confidence, 4),
            "raw": {
                "model": "DummyBackend",
                "filename": filename,
                "note": "no matching keyword, defaulting to healthy",
            },
        }


class TFLiteBackend(DiagnosisBackend):
    """TensorFlow Lite backend for on-device inference.

    Loads a TFLite model from a path specified in Django settings
    (DIAGNOSIS_MODEL_PATH). Falls back to DummyBackend if the model file
    is not found.
    """

    def __init__(self, model_path: Optional[str] = None):
        self.model_path = model_path
        self.interpreter = None
        self.input_details = None
        self.output_details = None
        self._loaded = False

        if model_path and os.path.exists(model_path):
            self._load_model(model_path)

    def _load_model(self, model_path: str):
        """Load the TFLite interpreter."""
        try:
            import tensorflow as tf
            self.interpreter = tf.lite.Interpreter(model_path=model_path)
            self.interpreter.allocate_tensors()
            self.input_details = self.interpreter.get_input_details()
            self.output_details = self.interpreter.get_output_details()
            self._loaded = True
        except ImportError:
            # TensorFlow not installed; fall back to dummy
            pass
        except Exception:
            # Model file corrupted or incompatible; fall back to dummy
            pass

    def predict(self, image_path: str) -> Dict[str, Any]:
        """Run TFLite inference on a single image.

        The image is loaded with Pillow, converted to the format expected
        by the TFLite model (typically resized, normalized, and possibly
        quantized), and passed to the interpreter.
        """
        if not self._loaded or self.interpreter is None:
            # Fall back to dummy backend
            from .backends import DummyBackend  # circular import avoided at module level
            dummy = DummyBackend()
            return dummy.predict(image_path)

        try:
            from PIL import Image as PILImage
            import numpy as np

            # Load and preprocess image
            pil_image = PILImage.open(image_path).convert("RGB")

            # Determine target size from input details, or use a default
            target_size = (224, 224)
            if self.input_details and "shape" in self.input_details[0]:
                target_size = tuple(self.input_details[0]["shape"][:2])

            pil_image = pil_image.resize(target_size)

            # Convert to numpy array and normalize
            input_data = np.expand_dims(np.array(pil_image), axis=0).astype(
                self.input_details[0]["dtype"]
            )

            # Apply quantization if the model requires it
            if self.input_details[0].get("quantization"):
                scale, zero_point = self.input_details[0]["quantization"]
                input_data = (input_data / scale + zero_point).astype(
                    self.input_details[0]["dtype"]
                )

            # Run inference
            self.interpreter.set_tensor(self.input_details[0]["index"], input_data)
            self.interpreter.invoke()

            # Get output
            output_index = self.output_details[0]["index"]
            output_data = self.interpreter.get_tensor(output_index)[0]

            # Convert to probabilities (softmax if not already)
            # For simplicity, apply a basic normalization
            exp_scores = np.exp(output_data - np.max(output_data))
            probabilities = exp_scores / np.sum(exp_scores)

            # Get top prediction
            top_idx = int(np.argmax(probabilities))
            confidence = float(probabilities[top_idx])

            # Map index to disease slug - this would typically come from a label map
            # For the MVP, we'll use a fixed set of disease classes
            disease_labels = [
                "healthy",
                "early_blight",
                "late_blight",
                "rust",
                "powdery_mildew",
                "leaf_spot",
            ]

            if top_idx < len(disease_labels):
                disease_slug = disease_labels[top_idx]
            else:
                disease_slug = "healthy"

            return {
                "disease_slug": disease_slug,
                "confidence": round(confidence, 4),
                "raw": {
                    "model": "TFLiteBackend",
                    "output_index": output_index,
                    "top_probabilities": dict(zip(disease_labels, probabilities.tolist())),
                },
            }

        except Exception as e:
            # On any error during inference, fall back to dummy
            from .backends import DummyBackend
            dummy = DummyBackend()
            return dummy.predict(image_path)