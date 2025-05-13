from pydantic import BaseModel, Field
from typing import Optional

class RoleCreate(BaseModel):
    role_name: str = Field(..., min_length=1, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")

class RoleUpdate(BaseModel):
    role_name: Optional[str] = Field(None, min_length=1, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")

class RoleResponse(BaseModel):
    id: int
    role_name: str