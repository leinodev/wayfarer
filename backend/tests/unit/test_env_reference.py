"""docs/self-hosting.md documents every setting the server reads."""

from pathlib import Path

from app.core.config import Settings

DOC = Path(__file__).resolve().parents[3] / "docs" / "self-hosting.md"


def test_every_setting_is_in_the_environment_reference() -> None:
    text = DOC.read_text()
    missing = [name.upper() for name in Settings.model_fields if f"`{name.upper()}`" not in text]
    assert missing == []
