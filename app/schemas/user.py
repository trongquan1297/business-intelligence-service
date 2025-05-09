from pydantic import BaseModel
from typing import List, Optional

class UserSearchItem(BaseModel):
    username: str
    avatar_url: Optional[str]

class UserSearchResponse(BaseModel):
    users: List[UserSearchItem]

class UserMeResponse(BaseModel):
    username: str
    email: Optional[str]
    avatar_url: Optional[str]
    role: Optional[str]