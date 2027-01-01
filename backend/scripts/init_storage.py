"""Create the artefact bucket and its CORS rule (idempotent).

make db-up       # runs this after the storage container is healthy
"""

from app.core.config import get_settings
from app.core.storage import ensure_bucket


def main() -> None:
    settings = get_settings()
    ensure_bucket(settings)
    print(f"Bucket {settings.s3_bucket!r} ready at {settings.s3_endpoint_url}")


if __name__ == "__main__":
    main()
