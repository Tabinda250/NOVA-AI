from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str | None = None
    filename: str
    mime_type: str
    file_size: int
    status: str
    chunk_count: int
    created_at: datetime
