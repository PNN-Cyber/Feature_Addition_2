from pydantic import BaseModel, Field


class ReadmeItem(BaseModel):
    """A single README file discovered in a GitLab project."""

    path: str = Field(..., description="Full path within the repository, e.g. 'docs/README.md'.")
    name: str = Field(..., description="File basename, e.g. 'README.md'.")
    is_default: bool = Field(
        default=False,
        description="True when this is the root-level README (displayed by default).",
    )


class ReadmeListResponse(BaseModel):
    """Response for the README discovery endpoint."""

    project_id: int = Field(..., description="GitLab project ID that was scanned.")
    branch: str = Field(..., description="Git branch that was scanned.")
    readmes: list[ReadmeItem] = Field(default_factory=list, description="All README files found.")
    default: str | None = Field(
        default=None,
        description="Path of the default README (root-level), or null if none exists.",
    )


class ReadmeContentResponse(BaseModel):
    """Response for the README content endpoint."""

    project_id: int = Field(..., description="GitLab project ID.")
    branch: str = Field(..., description="Git branch the file was read from.")
    path: str = Field(..., description="Full path of the file within the repository.")
    content: str = Field(..., description="Decoded text content of the README file.")
