from fastapi import APIRouter, Depends, HTTPException, status
from app.dependencies import get_current_user
from app.model.role import RoleModel
from app.schemas.role import RoleCreate, RoleUpdate, RoleResponse
from typing import List
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(role: RoleCreate, username: str = Depends(get_current_user)):
    """
    Create a new role (superadmin only).
    """
    result = await RoleModel.create_role(role.role_name, username)
    return RoleResponse(**result)

@router.get("/", response_model=List[RoleResponse])
async def get_all_roles(username: str = Depends(get_current_user)):
    """
    Retrieve all roles (superadmin only).
    """
    roles = await RoleModel.get_all_roles(username)
    return [RoleResponse(**role) for role in roles]

@router.get("/{role_id}", response_model=RoleResponse)
async def get_role(role_id: int, username: str = Depends(get_current_user)):
    """
    Retrieve a specific role by ID (superadmin only).
    """
    role = await RoleModel.get_role(role_id, username)
    return RoleResponse(**role)

@router.put("/{role_id}", response_model=RoleResponse)
async def update_role(role_id: int, role: RoleUpdate, username: str = Depends(get_current_user)):
    """
    Update a role's name (superadmin only).
    """
    if role.role_name is None:
        logger.warning(f"No changes provided for role update: id {role_id}")
        raise HTTPException(status_code=400, detail="No changes provided")
    result = await RoleModel.update_role(role_id, role.role_name, username)
    return RoleResponse(**result)

@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(role_id: int, username: str = Depends(get_current_user)):
    """
    Delete a role if not assigned (superadmin only).
    """
    await RoleModel.delete_role(role_id, username)
    return None