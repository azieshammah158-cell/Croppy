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


class ONNXBackend(DiagnosisBackend):
    """ONNX Runtime backend for crop disease inference.

    Loads a MobileNetV2 trained on PlantVillage (see ``diagnosis/ml/``) and
    runs it with onnxruntime on CPU. Falls back to DummyBackend if the model,
    onnxruntime or the input cannot be handled.

    The model contract is the ImageNet one: 224x224 RGB, NCHW float32,
    pixel/255 then ``(x - mean) / std`` with the ImageNet statistics. The same
    preprocessing lives in ``diagnosis/ml/dataset.py:preprocess``.
    """

    DEFAULT_LABELS = [
        "healthy",
        "early_blight",
        "late_blight",
        "rust",
        "powdery_mildew",
        "leaf_spot",
    ]

    # ImageNet preprocessing the exported model was trained with.
    INPUT_SIZE = 224
    RESIZE_SIZE = 256
    MEAN = (0.485, 0.456, 0.406)
    STD = (0.229, 0.224, 0.225)

    def __init__(self, model_path: Optional[str] = None, labels: Optional[list] = None):
        self.model_path = model_path
        self.labels = labels or list(self.DEFAULT_LABELS)
        self.session = None
        self.input_name = None
        self._loaded = False

        if model_path and os.path.exists(model_path):
            self._load_labels(model_path)
            self._load_model(model_path)

    def _load_labels(self, model_path: str):
        labels_path = os.path.join(os.path.dirname(model_path), "labels.json")
        if os.path.exists(labels_path):
            try:
                import json

                with open(labels_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, list) and loaded:
                    self.labels = loaded
            except Exception:
                pass

    def _load_model(self, model_path: str):
        try:
            import onnxruntime as ort

            self.session = ort.InferenceSession(
                model_path, providers=["CPUExecutionProvider"]
            )
            self.input_name = self.session.get_inputs()[0].name
            self._loaded = True
        except Exception:
            self._loaded = False

    def _preprocess(self, image_path: str) -> np.ndarray:
        """Resize shorter side to 256, centre-crop 224, ImageNet-normalise."""
        img = Image.open(image_path).convert("RGB").resize(
            (self.RESIZE_SIZE, self.RESIZE_SIZE), Image.BILINEAR
        )
        offset = (self.RESIZE_SIZE - self.INPUT_SIZE) // 2
        img = img.crop((offset, offset, offset + self.INPUT_SIZE, offset + self.INPUT_SIZE))

        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = (arr - np.asarray(self.MEAN, dtype=np.float32)) / np.asarray(
            self.STD, dtype=np.float32
        )
        # HWC -> CHW, add batch dim
        arr = np.transpose(arr, (2, 0, 1))[np.newaxis, ...]
        return np.ascontiguousarray(arr, dtype=np.float32)

    def predict(self, image_path: str) -> Dict[str, Any]:
        if not self._loaded or self.session is None:
            return DummyBackend().predict(image_path)

        try:
            input_data = self._preprocess(image_path)
            outputs = self.session.run(None, {self.input_name: input_data})
            logits = np.asarray(outputs[0][0], dtype=np.float32)
            exp_scores = np.exp(logits - np.max(logits))
            probs = exp_scores / np.sum(exp_scores)

            top_idx = int(np.argmax(probs))
            confidence = float(probs[top_idx])
            disease_slug = self.labels[top_idx] if top_idx < len(self.labels) else "healthy"

            return {
                "disease_slug": disease_slug,
                "confidence": round(confidence, 4),
                "raw": {
                    "model": "ONNXBackend",
                    "model_path": self.model_path,
                    "top_probabilities": {
                        label: round(float(p), 4)
                        for label, p in zip(self.labels, probs.tolist())
                    },
                },
            }
        except Exception:
            return DummyBackend().predict(image_path)