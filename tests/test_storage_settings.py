"""Media storage selection: local disk by default, S3-compatible when asked.

Settings are read once at import time, so each case runs in a fresh interpreter
instead of trying to reload ``config.settings`` in-process.
"""

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROBE = """
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()
from django.core.files.storage import storages
from django.conf import settings
print(settings.STORAGES["default"]["BACKEND"])
print(type(storages["default"]).__name__)
"""


def _probe(extra_env):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("AWS_") and key != "USE_S3_MEDIA"
    }
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def test_media_is_local_by_default():
    result = _probe({})
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == [
        "django.core.files.storage.FileSystemStorage",
        "FileSystemStorage",
    ]


def test_use_s3_media_switches_the_storage_backend():
    result = _probe(
        {
            "USE_S3_MEDIA": "true",
            "AWS_STORAGE_BUCKET_NAME": "croppy-media",
            "AWS_S3_ENDPOINT_URL": "https://example.invalid",
            "AWS_S3_REGION_NAME": "auto",
            "AWS_ACCESS_KEY_ID": "test-key",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
        }
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == [
        "storages.backends.s3.S3Storage",
        "S3Storage",
    ]
