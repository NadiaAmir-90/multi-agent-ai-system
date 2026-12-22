from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Identifier = Annotated[str, StringConstraints(pattern=r"^\S(?:.*\S)?$")]


class GenerationModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
