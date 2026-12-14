from datetime import datetime
from typing import Any, Dict

from pydantic import BaseModel


class JobEventOut(BaseModel):
    id: int
    job_id: str
    seq: int
    type: str
    payload: Dict[str, Any]
    created_at: datetime
