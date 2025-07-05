from pydantic import BaseModel, Field, EmailStr, HttpUrl
from typing import List, Optional

class UserSearchItem(BaseModel):
    username: str
    avatar_url: Optional[str]

class UserSearchResponse(BaseModel):
    users: List[UserSearchItem]

# class UserMeResponse(BaseModel):
#     username: str
#     email: Optional[str]
#     avatar_url: Optional[str]
#     role: Optional[str]

class UserLogin(BaseModel):
    username: str
    password: str

class UserMeResponse(BaseModel):
    username: str
    email: Optional[str]
    active: bool
    avatar_url: Optional[str]
    role: Optional[str]

class UserCreate(BaseModel):
    username: str = Field(..., min_length=1, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(..., min_length=6, pattern=r'^[a-zA-Z0-9@#$%^&*()_+\-=\[\]{};:\'",.<>/?\\|`~]+$')
    email: Optional[str] = None
    active: bool = True

class UserUpdate(BaseModel):
    password: Optional[str] = Field(None, min_length=6, max_length=255,pattern=r'^[a-zA-Z0-9@#$%^&*()_+\-=\[\]{};:\'",.<>/?\\|`~]+$')
    active: Optional[bool] = None

class UserResponse(BaseModel):
    username: str
    email: Optional[str]
    active: bool
    avatar_url: Optional[str]

class UserGrantRole(BaseModel):
    username: str
    role: str