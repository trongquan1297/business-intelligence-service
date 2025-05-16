from fastapi import APIRouter, Depends, HTTPException, status
from app.model.dataset import DatasetModel
from app.dependencies import get_current_user
from typing import List
from app.schemas.dataset import DatasetCreate, DatasetResponse, DatasetListResponse, DatasetDeleteResponse, DatasetPermissionCreate, DatasetPermissionResponse

router = APIRouter()

@router.post("/", response_model=DatasetResponse)
async def create_dataset(dataset: DatasetCreate, current_user: str = Depends(get_current_user)):
    """
    Create a new dataset with schema_name.
    Requires JWT authentication and table_name, database, schema_name in the request body.
    """
    dataset_id = DatasetModel.create_dataset(
        database=dataset.database,
        table_name=dataset.table_name,
        schema_name=dataset.schema_name
    )
    return {
        "id": dataset_id,
        "table_name": dataset.table_name,
        "schema_name": dataset.schema_name,
        "message": "Dataset created successfully"
    }

@router.get("/get", response_model=DatasetListResponse)
async def get_datasets(current_user: str = Depends(get_current_user)):
    """
    Retrieve a list of all datasets with schema_name.
    Requires JWT authentication.
    """
    datasets = DatasetModel.get_all_datasets(current_user)
    return {"datasets": datasets}

@router.delete("/{dataset_id}", response_model=DatasetDeleteResponse)
async def delete_dataset(dataset_id: int, current_user: str = Depends(get_current_user)):
    """
    Delete a dataset from the datasets table by ID.
    Requires JWT authentication.
    Returns the ID of the deleted dataset and a confirmation message.
    """
    success = DatasetModel.delete_dataset(dataset_id)
    if not success:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {
        "id": dataset_id,
        "message": "Dataset deleted successfully"
    }

@router.post("/grant", response_model=DatasetPermissionResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset_permission(
    permission: DatasetPermissionCreate,
    current_user: str = Depends(get_current_user)
):
    """
    Create a new dataset permission (superadmin only).
    """
    result = await DatasetModel.create_permission(
        permission.dataset_id,
        permission.entity_type,
        permission.entity_id,
        permission.permission_type,
        current_user
    )
    return DatasetPermissionResponse(**result)

@router.delete("/grant/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dataset_permission(
    permission_id: int,
    current_user: str = Depends(get_current_user)
):
    """
    Delete a dataset permission (superadmin only).
    """
    await DatasetModel.delete_permission(permission_id, current_user)
    return None

@router.get("/grant/{dataset_id}", response_model=List[DatasetPermissionResponse])
async def get_dataset_permissions(
    dataset_id: int,
    current_user: str = Depends(get_current_user)
):
    """
    Retrieve all dataset permissions (superadmin only).
    """
    permissions = await DatasetModel.get_dataset_permissions(dataset_id, current_user)
    return [DatasetPermissionResponse(**permission) for permission in permissions]

