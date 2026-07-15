from pydantic import BaseModel

class AttendanceCheckInOut(BaseModel):
    """Payload for attendance check‑in / check‑out via QR scan."""
    corpus_username: str
