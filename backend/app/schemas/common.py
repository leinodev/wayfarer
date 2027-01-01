from typing import Annotated

from pydantic import AfterValidator, ConfigDict, StringConstraints

from app.core.dates import is_valid_timezone


def _check_timezone(tz: str) -> str:
    if not is_valid_timezone(tz):
        raise ValueError("Unknown timezone")
    return tz


Timezone = Annotated[str, AfterValidator(_check_timezone)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]

# Response models: fields with defaults are always present in the output, so mark them
# required in the OpenAPI schema (keeps the generated frontend types honest).
OUT_CONFIG = ConfigDict(from_attributes=True, json_schema_serialization_defaults_required=True)
