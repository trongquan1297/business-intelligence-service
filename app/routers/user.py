from fastapi import APIRouter, Depends, HTTPException
from app.dependencies import get_current_user
from app.model.user import UserModel
from app.schemas.user import UserSearchResponse, UserMeResponse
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
    Lấy thông tin người dùng hiện tại: username, email, avatar_url, role.
    """
    try:
        # Call UserModel to get user info
        user_info = await UserModel.get_user_info(current_user)
        if not user_info:
            logger.warning(f"Route: User not found for username '{current_user}'")
            raise HTTPException(status_code=404, detail="User not found")
        
        logger.info(f"Route: Retrieved user info for {current_user}")
        return UserMeResponse(**user_info)
    except Exception as e:
        logger.error(f"Route: Failed to get user info: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get user info")