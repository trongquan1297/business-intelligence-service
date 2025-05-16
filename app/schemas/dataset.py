from pydantic import BaseModel, Field
from typing import List
from enum import Enum

class DatasetCreate(BaseModel):
    table_name: str
    database: str
    schema_name: str

class Dataset(BaseModel):
    id: int
    database: str
    table_name: str
    schema_name: str

class DatasetResponse(BaseModel):
    id: int
    table_name: str
    schema_name: str
    message: str

class DatasetListResponse(BaseModel):
    datasets: List[Dataset]

class DatasetDeleteResponse(BaseModel):
    id: int
    message: str

class PermissionType(str, Enum):
    read = "read"
    write = "write"

class EntityType(str, Enum):
    user = "user"
    group = "group"

class DatasetPermissionCreate(BaseModel):
    dataset_id: int = Field(..., gt=0)
    entity_type: EntityType
    entity_id: str = Field(..., min_length=1, max_length=50)
    permission_type: PermissionType

class DatasetPermissionResponse(BaseModel):
    id: int
    dataset_id: int
    entity_type: EntityType
    entity_id: str
    permission_type: PermissionType