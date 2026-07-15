from pydantic import BaseModel


class TeamCoordinatorDesignatePayload(BaseModel):
    user_id: int


class TeamCoordinatorRecord(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_corpus_username: str
    team_id: int
    team_name: str
    assigned_by: int | None = None
    assigner_name: str
    assigned_at: str
    revoked_at: str | None = None
    is_active: bool

    model_config = {"from_attributes": True}
