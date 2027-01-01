"""Print the API's OpenAPI schema so the frontend can generate types without a running server.

python -m scripts.export_openapi [--modules finances,...]
"""

import argparse
import json
import sys
from collections.abc import Sequence

from app.main import create_app


def main(argv: Sequence[str]) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modules", default="", help="comma-separated module ids to include")
    args = parser.parse_args(argv)
    modules = [m.strip() for m in args.modules.split(",") if m.strip()]
    json.dump(create_app(modules=modules).openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main(sys.argv[1:])
