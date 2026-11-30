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
   | `MEDIA_ROOT` | `media/` | Where uploads are stored (mount a volume in production) |
   | `USE_S3_MEDIA` | `False` | Store uploads in S3-compatible object storage instead of `MEDIA_ROOT` |
   | `AWS_STORAGE_BUCKET_NAME` | *(unset)* | Bucket name, required when `USE_S3_MEDIA=True` |
   | `AWS_S3_ENDPOINT_URL` | *(unset)* | Custom endpoint for R2/B2/Wasabi/MinIO (omit for AWS S3) |
   | `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | *(unset)* | Bucket credentials |
   | `AWS_S3_REGION_NAME` | *(unset)* | Region (`auto` for R2, e.g. `eu-west-1` for S3) |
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

The shipped model is a MobileNetV2 fine-tuned on PlantVillage.

- File: `diagnosis/ml/crop_disease_model.onnx` (~9.1 MB), plus `labels.json` and `metrics.json`
- Runs on `onnxruntime` on CPU — no GPU or TensorFlow install needed
- Classes: `healthy`, `early_blight`, `late_blight`, `rust`, `powdery_mildew`, `leaf_spot`
- Input: 224×224 RGB, NCHW float32, ImageNet normalisation (mean/std)
- Falls back to the dummy backend if the model file or `onnxruntime` is missing

**Retrain / re-export the model** (needs `torch` + `onnxruntime.quantization` — these are development-only, see `requirements-dev.txt`):

```bash
python -m diagnosis.ml.download_dataset          # downloads PlantVillage (first time only)
python -m diagnosis.ml.train_export --epochs 8  # fine-tunes and writes diagnosis/ml/crop_disease_model.onnx
python -m diagnosis.ml.eval_field --data-dir photos  # measure on your own field photos
```

`download_dataset.py` fetches PlantVillage from https://huggingface.co/datasets/DScomp380/plant_village
(parquet shards, ~860 MB) and maps its 38 crop/disease classes onto the app's six label slugs. The prepared
folders live under `diagnosis/ml/data/plantvillage/`, which is gitignored — the dataset is never committed.

**What the shipped numbers mean (and what they do not mean).**

`metrics.json` reports PlantVillage accuracy: **96.95% test accuracy, 0.9709 macro F1** on a stratified
70/15/15 hold-out (seed 1337, classes balanced to ~1500 images each). PlantVillage photographs are single leaves
on plain backgrounds, lit in a lab; real farm photos are whole plants, uneven light, dirt, shadows, and whole
leaves with mixed disease spots. **These accuracy figures are PlantVillage accuracy only. They do not transfer to
field photos.** Treat the model as a first guess, not a field agronomist. If you have real photos, run
`eval_field.py` on them to get realistic numbers (see the `eval_field.py` section above).

#### Hold-out evaluation on your own photos (`eval_field.py`)

`diagnosis/ml/eval_field.py` runs the packaged model against a folder of real field photos and reports the same
metrics as the training pipeline — accuracy, macro F1, per-class precision/recall, and a confusion-matrix image.

Folders are arranged per class, e.g.:

```
field_photos/
  healthy/*.jpg
  early_blight/*.jpg
  late_blight/*.jpg
  rust/*.jpg
  powdery_mildew/*.jpg
  leaf_spot/*.jpg
```

You can cover only the classes you have photos for; missing classes are listed as not present and do not appear in
the report. The output is `field_metrics.json` and `field_confusion_matrix.png` in the folder you pass.

```bash
python -m diagnosis.ml.eval_field --data-dir field_photos
python -m diagnosis.ml.eval_field --data-dir photos --model-path other.onnx --output-dir out --report-name july1
```

Compare the result with `diagnosis/ml/metrics.json` with the caveat that PlantVillage accuracy does not transfer.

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

GitHub Actions runs `check`, `makemigrations --check`, `collectstatic` and the full suite on every push and pull request, then builds the Docker image and smoke tests `/healthz/` inside the running container (`.github/workflows/tests.yml`).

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

### Option A — PaaS (Render / Railway / Fly.io)

All three platforms use the same contract: a Gunicorn process from `Procfile`, a
`python manage.py migrate --noinput` release step, a PostgreSQL `DATABASE_URL`,
and persistent storage for uploads — either a volume mounted at `MEDIA_ROOT` or
an S3-compatible bucket (see below). Pick one:

**Render**

1. New → Blueprint (or Web Service) pointing at this repository; it detects `Procfile`.
2. Release command: `python manage.py migrate --noinput`.
3. Create a Render PostgreSQL instance and copy its *Internal Database URL* into `DATABASE_URL`.
4. Add a disk (e.g. 1 GB) mounted at `/data`, and set `MEDIA_ROOT=/data/media`.
5. Set the environment from the table above, with `ALLOWED_HOSTS` and
   `CSRF_TRUSTED_ORIGINS` using the `*.onrender.com` hostname you were given.

**Railway**

1. New Project → Deploy from repo; add a PostgreSQL plugin (it injects `DATABASE_URL`).
2. The image reads Railway's `PORT` (falling back to 8000), and `railway.json`
   points the health check at `/healthz/`, so deploys only go live when the app
   and database answer. Push with `railway up`, or connect the GitHub repo.
3. Persistent uploads: attach a volume mounted at `/data` and set
   `MEDIA_ROOT=/data/media` (the container runs as a non-root user, so check the
   mount's permissions), or skip the disk and configure object storage below.
4. Generate a public domain, then set `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` to it.

**Fly.io**

```bash
fly launch --no-deploy          # keep the existing Dockerfile
fly postgres create            # then: fly postgres attach <db-name>
fly volumes create croppy_media --size 1
fly secrets set SECRET_KEY=... ALLOWED_HOSTS=croppy.fly.dev \
  CSRF_TRUSTED_ORIGINS=https://croppy.fly.dev SECURE_SSL_REDIRECT=True
fly deploy
```

Add this to `fly.toml` so uploads land on the volume:

```toml
[[mounts]]
  source = "croppy_media"
  destination = "/data"

[env]
  MEDIA_ROOT = "/data/media"
```

Then run the release step once: `fly ssh console -C "python manage.py migrate --noinput"`.

### Object storage for uploads (instead of a volume)

If you would rather not manage a disk — or you run more than one instance — keep
uploads in S3-compatible object storage. The image ships with `django-storages`,
so it works with AWS S3, Cloudflare R2 (no egress fees), Backblaze B2, Wasabi and
MinIO:

```bash
USE_S3_MEDIA=True
AWS_STORAGE_BUCKET_NAME=croppy-media
AWS_S3_ENDPOINT_URL=https://<account-id>.r2.cloudflarestorage.com   # R2; omit for AWS S3
AWS_S3_REGION_NAME=auto                                             # R2; e.g. eu-west-1 for S3
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
```

Buckets are treated as private by default, so file URLs are signed and expire.
For a public bucket behind a custom domain also set `AWS_QUERYSTRING_AUTH=False`
and `AWS_S3_CUSTOM_DOMAIN=cdn.example.com`. While `USE_S3_MEDIA=True`,
`MEDIA_ROOT` is ignored; files already uploaded to the volume are not migrated
automatically, so switch this before going live or copy the objects across.

### Verify the staging deployment from outside

`/healthz/` is public and checks the database, so it is the one request that
proves the container, the settings and the database are all wired up. From your
machine, not from the host's shell:

```bash
curl -fsS https://<your-staging-host>/healthz/
# {"status": "ok", "database": "ok"}
```

A non-200 here (or a 400 from `ALLOWED_HOSTS`) means the deployment is not ready
even if the build succeeded. Worth adding the same URL as the platform's health
check so bad deploys stop receiving traffic.

### Option B — Docker

```bash
docker build -t croppy .
docker run -p 8000:8000 --env-file .env croppy
```

The image installs runtime dependencies only, collects static files, runs migrations on start, and exposes `/healthz/` as its build-time and runtime health check. See `.github/workflows/tests.yml` for the container smoke test.

### Operational notes

- **Media uploads**: choose one of two persistent stores. A volume: `MEDIA_ROOT` must be writable *and* persistent — it defaults to `BASE_DIR/media`, which on a container platform is the ephemeral writable layer, so mount a volume and set `MEDIA_ROOT` to it (see the platform steps above); Django only serves that directory when `DEBUG=True`, so serve it from the reverse proxy in production. Or object storage: set `USE_S3_MEDIA=True` with a bucket (see above), which also keeps uploads working across multiple instances. The diagnosis service writes a temporary copy to local storage during each request either way.
- **Workers**: each Gunicorn worker loads its own ONNX session (~9 MB of weights, float32), so memory is dominated by the model file per worker. Increase `--workers` before raising `--threads`.
- **Async diagnosis**: the `run_diagnosis()` call is synchronous by design; move it to Celery if volumes grow.
