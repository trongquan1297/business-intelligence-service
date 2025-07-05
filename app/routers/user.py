from fastapi import APIRouter, Depends, HTTPException, status
from app.dependencies import get_current_user
from app.model.user import UserModel
from app.schemas.user import UserSearchResponse, UserMeResponse, UserResponse, UserCreate, UserUpdate, UserGrantRole
from typing import List
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/search", response_model=UserSearchResponse)
async def search_users(query: str, current_user: str = Depends(get_current_user)):
    """
    Tìm kiếm người dùng theo username (autocomplete).
    Trả về danh sách username khớp với query.
    """
    # Validate query
    if not query or len(query.strip()) < 1:
        logger.warning("Search query is empty or too short")
        raise HTTPException(status_code=400, detail="Query must be a non-empty string")
    
    try:
        # Call UserModel to perform search
        users = await UserModel.search_users(query)
        logger.info(f"Route: Found {len(users)} users for query '{query}' by user {current_user}")
        return UserSearchResponse(users=users)
    except Exception as e:
        logger.error(f"Route: Failed to search users: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to search users")
    
@router.get("/me", response_model=UserMeResponse)
async def get_me(current_user: str = Depends(get_current_user)):
    """
    Lấy thông tin người dùng hiện tại: username, email, active, avatar_url, role.
    """
    try:
        # Call UserModel to get user info
        user_info = await UserModel.get_user_info(current_user)
        if not user_info:
            logger.warning(f"Route: User not found for username '{current_user}'")
            raise HTTPException(status_code=404, detail="User not found")
        return UserMeResponse(**user_info)
    except Exception as e:
        logger.error(f"Route: Failed to get user info: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get user info")
    

@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, current_user: str = Depends(get_current_user)):
    """
    Create a new user (superadmin only).
    """
    result = await UserModel.create_user(
        user.username,
        user.password,
        user.email,
        user.active,
        current_user
    )
    return UserResponse(**result)

@router.put("/{username}", response_model=UserResponse)
async def update_user(
    username: str,
    user: UserUpdate,
    current_user: str = Depends(get_current_user)
):
    if user.password is None and user.active is None:
        logger.warning(f"No changes provided for user update: {username}")
        raise HTTPException(status_code=400, detail="No changes provided")
    result = await UserModel.update_user(username, user.password, user.active, current_user)
    return UserResponse(**result)

@router.delete("/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(username: str, current_user: str = Depends(get_current_user)):
    """
    Delete a user if not referenced (superadmin only).
    """
    await UserModel.delete_user(username, current_user)
    return None

@router.get("", response_model=List[UserResponse])
async def get_all_users(current_user: str = Depends(get_current_user)):
    """
    Retrieve all users (superadmin only).
    """
    users = await UserModel.get_all_users(current_user)
    return [UserResponse(**user) for user in users]

@router.post("/grant", status_code=status.HTTP_204_NO_CONTENT)
async def grant_role(
    user: UserGrantRole,
    current_user: str = Depends(get_current_user)
):
    """
    Grant a role to a user (superadmin only).
    """
    await UserModel.grant_role(user.username, user.role, current_user)
    return None
