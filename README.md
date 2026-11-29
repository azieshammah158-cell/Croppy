# Crop Disease Monitoring Website

A Django-based web application for crop disease monitoring, farm/field/crop management, disease reporting, and ML-powered image diagnosis.

## Project Structure

```
Croppy/
├── config/           # Django project settings, URLs, WSGI/ASGI
├── accounts/         # User accounts, profiles, registration, roles
├── farms/            # Farm, field, and crop planting management
├── reports/          # Disease reports, diagnosis, CSV export
├── diagnosis/        # Diagnosis API + ML backends (ONNX / TFLite / dummy)
│   └── ml/           # Packaged ONNX model, labels.json, training script
├── knowledge/        # Disease knowledge base
├── dashboard/        # Charts, maps, outbreak alerts, health probe
├── templates/        # Django templates (Bootstrap 5)
├── static/           # CSS, JS assets
├── tests/            # pytest suite (models, views, API, backends)
├── requirements.txt  # Runtime dependencies
├── requirements-dev.txt  # Test/tooling dependencies
├── Dockerfile        # Production container image
└── Procfile          # Process definition for PaaS hosts
```

## Prerequisites

- Python 3.12+
- pip (Python package manager)

## Installation

1. **Clone and set up the environment:**

   ```bash
   git clone <repository-url>
   cd Croppy
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements-dev.txt
   ```

2. **Environment configuration:**

   Copy `.env.example` to `.env` and adjust as needed:

   ```bash
   cp .env.example .env
   ```

   Key `.env` variables:

   | Variable | Default | Description |
   |----------|---------|-------------|
   | `SECRET_KEY` | insecure dev key | Django secret key (generate a real one for production) |
   | `DEBUG` | `False` | Debug mode |
   | `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated allowed hosts |
   | `DATABASE_URL` | `sqlite:///db.sqlite3` | Database URL (PostgreSQL supported) |
   | `DIAGNOSIS_BACKEND` | `onnx` | ML backend: `onnx`, `tflite` or `dummy` |
   | `DIAGNOSIS_MODEL_PATH` | `diagnosis/ml/crop_disease_model.onnx` | Path to the model file |
   | `MAX_UPLOAD_SIZE` | `10485760` | Max upload size in bytes (10MB) |
   | `ALLOWED_IMAGE_TYPES` | `jpeg,png,webp` | Allowed image MIME types |
   | `CSRF_TRUSTED_ORIGINS` | *(empty)* | Required behind a proxy / custom domain |
   | `SECURE_SSL_REDIRECT` | `False` | Set `True` on an HTTPS deployment |

3. **Database setup:**

   ```bash
   python manage.py migrate
   ```

4. **Create superuser (optional, for admin access):**

   ```bash
   python manage.py createsuperuser
   ```

5. **Seed the database with sample data:**

   ```bash
   python manage.py seed_db
   ```

   Optional arguments:

   ```bash
   python manage.py seed_db --farms 5 --fields 8 --crops 3 --reports 20
   ```

   Creates:
   - 3 default diseases (Early Blight, Rust, Powdery Mildew) in the knowledge base
   - Farms, fields, and crop plantings
   - 10 disease reports with diagnoses
   - Outbreak alerts when threshold met

6. **Run the development server:**

   ```bash
   python manage.py runserver
   ```

   Visit `http://127.0.0.1:8000/`

## User Roles

- **Farmer**: Can create disease reports, view own reports, access dashboard
- **Agronomist**: Can create/manage diseases in knowledge base, view all reports
- **Admin**: Full access to all features, user management, CSV export

Authentication uses Django's built-in `auth.User` with `accounts.Profile` for role management. A `post_save` signal creates a `Profile` for every new user, and the registration views set the requested role explicitly.

## ML Diagnosis Backends

Backends are selectable via the `DIAGNOSIS_BACKEND` env var (see `diagnosis/backends.py`).

### ONNX Backend (default)

- Ships with a trained CNN (`diagnosis/ml/crop_disease_model.onnx`, ~15 KB) plus `labels.json`
- Runs on `onnxruntime` on CPU — no GPU or TensorFlow install needed
- Classes: `healthy`, `early_blight`, `late_blight`, `rust`, `powdery_mildew`, `leaf_spot`
- Accepts 64×64 RGB input, returns softmax probabilities and the top class
- Falls back to the dummy backend if the model file or `onnxruntime` is missing

To retrain / re-export the model (needs `torch` + `onnxscript`, see `requirements-dev.txt`):

```bash
python -m diagnosis.ml.train_export --epochs 8
```

Replace `build_dataset` in that script with a real labelled dataset (e.g. PlantVillage) and keep `CLASSES` in the same order as the backend to ship a production-quality model.

### TFLite Backend

- TensorFlow Lite inference (requires `tensorflow`)
- Set `DIAGNOSIS_BACKEND=tflite` and `DIAGNOSIS_MODEL_PATH` to use
- Falls back to the dummy backend if the model or TensorFlow is unavailable

### Dummy Backend

- Deterministic results from filename keywords (`blight`, `rust`, `mold`, `yellow`, `healthy`)
- No external dependencies; used for tests and offline development

## API Endpoints

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/api/diagnose/` | POST | Required | Run disease diagnosis on an uploaded image |
| `/api/legacy/` | POST | Required | Legacy form-based diagnosis endpoint |
| `/reports/export/csv/` | GET | Admin | Export disease reports as CSV |
| `/healthz/` | GET | Public | Liveness/readiness probe (checks the database) |

`POST /api/diagnose/` accepts `multipart/form-data`:

| Field | Required | Description |
|-------|----------|-------------|
| `image` | yes | JPEG / PNG / WebP file, max 10MB |
| `crop_planting_id` | no | Link the diagnosis to a crop planting |
| `symptoms_free_text` | no | Free-text symptom notes |
| `symptoms_checklist` | no | JSON array of symptoms |
| `severity` | no | Integer 1–5 (clamped) |
| `gps_lat`, `gps_lng` | no | Observation coordinates |

Example response:

```json
{
  "disease_slug": "early_blight",
  "confidence": 0.94,
  "recommended_treatment": "Remove affected leaves and apply copper-based fungicide",
  "raw": {"model": "ONNXBackend", "top_probabilities": {"healthy": 0.01, "early_blight": 0.94}}
}
```

## Tests

```bash
python -m pytest -q
```

The suite runs against the real URLconf and covers:

- **`tests/test_models.py`** — profiles/roles, farms, fields, crops, diseases, reports, diagnoses, treatments, images, cascades
- **`tests/test_views.py`** — page access, auth redirects, role permissions, CSV export
- **`tests/test_backend_api.py`** — diagnosis API validation and success paths, registration role assignment, farm/field/crop ownership scoping, report scoping, health probe
- **`tests/test_diagnosis_backend.py`** — ONNX model loading and inference, dummy backend, image validation, MIME detection, upload rewinding

GitHub Actions runs `check`, `makemigrations --check`, `collectstatic` and the full suite on every push and pull request (`.github/workflows/tests.yml`).

## Deployment

The app is ready to deploy with Gunicorn + WhiteNoise (static files) and PostgreSQL.

### Required production settings

```bash
DEBUG=False
SECRET_KEY=<50+ random characters>
ALLOWED_HOSTS=croppy.example.com
CSRF_TRUSTED_ORIGINS=https://croppy.example.com
DATABASE_URL=postgres://user:password@host:5432/cropdisease
SECURE_SSL_REDIRECT=True
DIAGNOSIS_BACKEND=onnx
```

Validate the configuration before going live:

```bash
python manage.py check --deploy
python manage.py migrate
python manage.py collectstatic --noinput
```

### Option A — PaaS (Render / Railway / Heroku)

`Procfile` starts Gunicorn. Release command: `python manage.py migrate --noinput`.

### Option B — Docker

```bash
docker build -t croppy .
docker run -p 8000:8000 --env-file .env croppy
```

The image installs runtime dependencies only, collects static files, runs migrations on start, and exposes `/healthz/` as its health check.

### Operational notes

- **Media uploads**: `MEDIA_ROOT` must be writable. Django only serves media when `DEBUG=True`, so on a real deployment point `MEDIA_URL` at object storage (S3, Cloudflare R2, etc.) or serve the directory from the reverse proxy.
- **Diagnosis images**: temporary files are written under `MEDIA_ROOT` and deleted after each request; keep the disk writable and sized for concurrent uploads.
- **Workers**: each Gunicorn worker loads its own ONNX session (~15 KB of weights), so memory scales gently. Increase `--workers` before raising `--threads`.
- **Async diagnosis**: the `run_diagnosis()` call is synchronous by design; move it to Celery if volumes grow.
