# Crop Disease Monitoring Website

A Django-based web application for crop disease monitoring, farm/field/crop management, disease reporting, and ML-powered diagnosis.

## Project Structure

```
cropdisease/
├── config/           # Django project settings, URLs, WSGI/ASGI
├── accounts/        # User accounts, profiles, registration
├── farms/           # Farm, field, and crop planting management
├── reports/         # Disease reports, diagnosis, CSV export
├── diagnosis/       # ML diagnosis backends (Dummy + TFLite)
├── knowledge/       # Disease knowledge base
├── dashboard/       # Charts, maps, outbreak alerts
├── templates/       # Django templates (Bootstrap 5)
├── static/          # CSS, JS assets
├── requirements.txt # Python dependencies
├── manage.py        # Django CLI
└── .env.example    # Environment variables
```

## Prerequisites

- Python 3.11+
- pip (Python package manager)

## Installation

1. **Clone and set up the environment:**

   ```bash
   git clone <repository-url>
   cd cropdisease
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Environment configuration:**

   Copy `.env.example` to `.env` and adjust as needed:

   ```bash
   cp .env.example .env
   ```

   Key `.env` variables:

   | Variable | Default | Description |
   |----------|---------|-------------|
   | `SECRET_KEY` | `django-insecure-dev-key-do-not-use` | Django secret key |
   | `DEBUG` | `True` | Debug mode |
   | `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Allowed hosts for production |
   | `DATABASE_URL` | `sqlite:///db.sqlite3` | Database URL (PostgreSQL supported) |
   | `DIAGNOSIS_BACKEND` | `dummy` | ML backend: `dummy` or `tflite` |
   | `DIAGNOSIS_MODEL_PATH` | `` | Path to TFLite model (required for `tflite` backend) |
   | `MAX_UPLOAD_SIZE` | `10485760` | Max upload size in bytes (10MB) |
   | `ALLOWED_IMAGE_TYPES` | `jpeg,png,webp` | Allowed image MIME types |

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

Authentication uses Django's built-in `auth.User` with `accounts.Profile` for role management.

## ML Diagnosis Backends

Two backends are available, selectable via `DIAGNOSIS_BACKEND` env var:

### Dummy Backend (default)

- Deterministic results based on filename keywords
- No external dependencies
- Used for development and testing

### TFLite Backend

- TensorFlow Lite model inference
- Set `DIAGNOSIS_BACKEND=tflite` and `DIAGNOSIS_MODEL_PATH` to use
- Falls back to dummy backend if model file not found

See `diagnosis/services.py` and `diagnosis/views.py` for the diagnosis API.

## API Endpoints

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/api/diagnose/` | POST | Required | Run disease diagnosis on image |
| `/api/legacy/` | POST | Required | Legacy diagnosis endpoint |
| `/reports/export/csv/` | GET | Admin | Export disease reports as CSV |
| `/api/` | - | - | API root |

## Tests

Run the test suite:

```bash
python -m pytest tests/ -q
```

Test coverage includes:

- **Model tests** (`tests/test_models.py`): 17 tests covering farms, fields, crops, diseases, reports, diagnoses, treatments, images
- **View tests** (`tests/test_views.py`): 17 tests covering auth, page access, API endpoints, CSV export

All 34 tests pass.

## Deployment Notes

- For production: set `DEBUG=False`, configure `ALLOWED_HOSTS`, use PostgreSQL
- Set `DIAGNOSIS_BACKEND=tflite` with a valid model path for production ML diagnosis
- Collect static files: `python manage.py collectstatic`
- Ensure `MEDIA_ROOT` is accessible and writable for uploaded diagnosis images
- Consider adding `celery` for asynchronous diagnosis if handling high report volumes

## License

MIT (or your project's license)
"# Croppy" 
