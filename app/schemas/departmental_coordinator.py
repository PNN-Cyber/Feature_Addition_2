from pydantic import BaseModel


class DepartmentalCoordinatorDesignatePayload(BaseModel):
    user_id: int


class DepartmentalCoordinatorRecord(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_corpus_username: str
    batch_id: int
    batch_name: str
    assigned_by: int | None = None
    assigner_name: str
    assigned_at: str
    revoked_at: str | None = None
    is_active: bool

    model_config = {"from_attributes": True}
