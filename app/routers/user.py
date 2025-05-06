from fastapi import APIRouter, Depends, HTTPException
from app.dependencies import get_current_user
from app.model.user import UserModel
from app.schemas.user import UserSearchResponse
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