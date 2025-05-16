from pydantic import BaseModel, Field
from typing import Optional, List

class GroupCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")

class GroupResponse(BaseModel):
    id: int
    name: str

class GroupMemberAdd(BaseModel):
    username: str = Field(..., min_length=1, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")

class GroupMemberResponse(BaseModel):
    username: str
    avatar_url: Optional[str]
    is_admin: bool

class GroupUpdate(BaseModel):
    username: str
    is_admin: Optional[bool] = None

    