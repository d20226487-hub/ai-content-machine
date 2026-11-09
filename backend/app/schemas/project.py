from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    # Shown as "Только для тестов" wherever the project is picked.
    is_test: bool = False
    # Active tables in the project — shown in Settings, and in the delete
    # confirmation (those tables fall back to "no project").
    table_count: int = 0
    created_at: datetime


class ProjectListResponse(BaseModel):
    items: list[ProjectRead]
    total: int
    page: int
    page_size: int


class ProjectWrite(BaseModel):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Project name can't be empty.")
        return v


class ProjectBulkCreate(BaseModel):
    """Pasted list: one project name per line."""

    text: str = Field(max_length=200_000)


class ProjectBulkResult(BaseModel):
    created: int = 0
    # Lines not added, with the reason (already exists / repeated / too long).
    skipped: list[dict] = Field(default_factory=list)
