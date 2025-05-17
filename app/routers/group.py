from fastapi import APIRouter, Depends, HTTPException, status, Request
from app.dependencies import get_current_user
from app.model.group import GroupModel
from app.schemas.group import GroupCreate, GroupResponse, GroupMemberAdd, GroupMemberResponse, GroupUpdate
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
async def create_group(group: GroupCreate, username: str = Depends(get_current_user)):
    """
    Create a new group (superadmin only).
    """
    result = await GroupModel.create_group(group.name, username)
    return GroupResponse(**result)

@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(group_id: int, username: str = Depends(get_current_user)):
    """
    Delete a group if not referenced (superadmin only).
    """
    await GroupModel.delete_group(group_id, username)
    return None

@router.post("/{group_id}", status_code=status.HTTP_201_CREATED)
async def add_group_member(
    group_id: int,
    member: GroupMemberAdd,
    username: str = Depends(get_current_user)
):
    """
    Add a user to a group (superadmin only).
    """
    await GroupModel.add_member(group_id, member.username, username)
    return {"message": f"User {member.username} added to group {group_id}"}

@router.delete("/{group_id}/members/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_group_member(
    group_id: int,
    username: str,
    current_user: str = Depends(get_current_user)
):
    """
    Remove a user from a group (superadmin only).
    """
    await GroupModel.remove_member(group_id, username, current_user)
    return None

@router.get("/", response_model=List[GroupResponse])
async def get_group_and_members(current_user: str = Depends(get_current_user)):
    """
    Retrieve group details and members (superadmin or group admin only).
    """
    groups = await GroupModel.get_groups(current_user)
    return [GroupResponse(**group) for group in groups]

@router.get("/{group_id}/members", response_model=List[GroupMemberResponse])
async def get_group_members(group_id: int, current_user: str = Depends(get_current_user)):
    """
    Retrieve members of a specific group (superadmin or group admin only).
    """
    members = await GroupModel.get_group_members(group_id, current_user)
    return [GroupMemberResponse(**member) for member in members]

@router.put("/{group_id}", response_model=Dict[str, str])
async def update_group(
    group_id: int,
    group: GroupUpdate,
    username: str = Depends(get_current_user)
):
    """
    Update a group's name (superadmin only).
    """
    if group.username is None:
        logger.warning(f"No changes provided for group update: id {group_id}")
        raise HTTPException(status_code=400, detail="No changes provided")
    result = await GroupModel.update_group(group_id, group.username, group.is_admin, username)
    return {"message": "Group updated successfully"}