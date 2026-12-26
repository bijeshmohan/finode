"""What one of the apps says after it stopped working. Every field has a shape that a sentence does not fit, so an
error's message, which can repeat what a person typed, is refused rather than logged."""

from typing import Annotated, Literal

from pydantic import StringConstraints
from sqlmodel import Field, SQLModel

# "Pixel 9 Pro", "iPhone17,3", "iOS 27.1", "1.0.0 (12)".
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[\w .,()+/-]+$")
]
# One place in the code: "app.finode.ui.tags.Tags.row(Tags.kt:41)", "Finode+0x1a2b4", "Row@/assets/index-abc.js:1:234".
Place = Annotated[str, StringConstraints(min_length=1, max_length=200, pattern=r"^[\w$.<>:/@+()~-]+$")]


class CrashReport(SQLModel):
    app: Literal["web", "ios", "android"]
    version: Label
    system: Label
    device: Label | None = None
    error: Place = Field(description="The error's type, never its message")
    places: list[Place] = Field(min_length=1, max_length=60, description="Where in the code, innermost first")
