from pydantic import BaseModel, Field, computed_field


class QAReport(BaseModel):
    pages_checked: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    scope: str = "Static HTML, CSS and manifest. No browser or network checks."

    @computed_field
    @property
    def passed(self) -> bool:
        return not self.errors
