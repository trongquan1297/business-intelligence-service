from fastapi import APIRouter, Depends, HTTPException, status, Response, Cookie
from fastapi.security import OAuth2PasswordBearer
from app.models import LoginRequest, SSORequest
from app.dependencies import get_current_user, create_access_token, create_refresh_token, store_refresh_token, validate_refresh_token, delete_refresh_token
from app.model.user import UserModel
from app.services.auth_service import authenticate_user, AppotaSSO
from app.services.user_service import check_sso_user_exists
import requests
import secrets
from typing import Optional
from datetime import timedelta, datetime
from zoneinfo import ZoneInfo
from config import APP_ACCESS_TOKEN_EXPIRE_MINUTES, APP_REFRESH_TOKEN_EXPIRE_DAYS, APP_CSRF_DOMAIN
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)

@router.post("/login", response_model=dict)
async def login(request: LoginRequest, response: Response):
    """
    Đăng nhập bằng username và password.
    Trả về JWT access token và refresh token nếu xác thực thành công.
    """
    if authenticate_user(request.username, request.password):
        access_token_expires = timedelta(minutes=APP_ACCESS_TOKEN_EXPIRE_MINUTES)
        # get role

        user_role = await UserModel.get_user_info(request.username)

        access_token = create_access_token(
            data={"sub": request.username, "role": user_role['role']}, expires_delta=access_token_expires
        )
        refresh_token = create_refresh_token()
        refresh_token_expires = datetime.now(ZoneInfo("Asia/Bangkok")) + timedelta(days=APP_REFRESH_TOKEN_EXPIRE_DAYS)
        store_refresh_token(request.username, refresh_token, refresh_token_expires)

        # Set CSRF token
        response.set_cookie(
            key="csrf_token",
            value=generate_csrf_token(),
            httponly=False,
            secure=True,
            samesite="None",
            domain=APP_CSRF_DOMAIN,
            path="/"
        )
        
        # Set cookies
        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            secure=True,
            samesite="None",
            domain=APP_CSRF_DOMAIN,
            max_age=int(access_token_expires.total_seconds()),
            path="/"
        )
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,  # Set to False for local testing without HTTPS
            samesite="None",
            domain=APP_CSRF_DOMAIN,
            max_age=APP_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60, 
            path="/"
        )
        
        logger.info(f"Issued tokens for user: {request.username}")
        return {"message": "Login successful"}
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

@router.post("/sso", response_model=dict)
async def sso_login(request: SSORequest, response: Response):
    """
    Đăng nhập qua Appota SSO bằng authorization code.
    Thiết lập access token và refresh token trong HttpOnly cookies.
    """
    try:
        sso = AppotaSSO()
        # Request access token from SSO
        access_token = sso.request_access_token(request.authorization_code)
        if not access_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Failed to obtain access token")

        # Get user info from SSO
        user_info = sso.get_me(access_token)
        if not user_info:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Failed to fetch user info from SSO")

        # Check if user exists in the system
        username = check_sso_user_exists(user_info)

        avatar = user_info.get('avatar', None)

        if not username:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"User with email {user_info.get('email', 'unknown')} does not exist in the system"
            )
        # Update avatar url into database
        await UserModel.update_avatar_url(avatar, username)

        # Tạo JWT access token và refresh token
        access_token_expires = timedelta(minutes=APP_ACCESS_TOKEN_EXPIRE_MINUTES)

        # Get role
        user_role = await UserModel.get_user_info(username)

        jwt_token = create_access_token(
            data={"sub": username, "avatar_url": avatar, "role": user_role['role']}, expires_delta=access_token_expires
        )
        refresh_token = create_refresh_token()
        refresh_token_expires = datetime.now(ZoneInfo("Asia/Bangkok")) + timedelta(days=APP_REFRESH_TOKEN_EXPIRE_DAYS)
        store_refresh_token(username, refresh_token, refresh_token_expires)

        # Set CSRF token
        response.set_cookie(
            key="csrf_token",
            value=generate_csrf_token(),
            httponly=False, 
            secure=True,
            samesite="None",
            domain=APP_CSRF_DOMAIN,
            path="/"
        )
        
        # Set cookies
        response.set_cookie(
            key="access_token",
            value=jwt_token,
            httponly=True,
            secure=True,
            samesite="None",
            domain=APP_CSRF_DOMAIN,
            max_age=int(access_token_expires.total_seconds()),
            path="/"
        )
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="None",
            domain=APP_CSRF_DOMAIN,
            max_age=APP_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60, 
            path="/"
        )
        
    
        return {"message": "SSO login successful"}
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"SSO request failed: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"SSO authentication failed: {str(e)}")
    
@router.post("/refresh", response_model=dict)
async def refresh_access_token(
    response: Response,
    refresh_token: Optional[str] = Cookie(None)
):
    """
    Tạo access token mới bằng refresh token từ cookie.
    Thiết lập access token và refresh token mới trong HttpOnly cookies.
    """
    if not refresh_token:
        logger.warning("Refresh token missing in cookie")
        raise HTTPException(status_code=400, detail="Refresh token is required")
    if not isinstance(refresh_token, str) or not refresh_token.strip():
        logger.warning(f"Invalid refresh token format: {refresh_token}")
        raise HTTPException(status_code=400, detail="Refresh token must be a non-empty string")
    
    token_data = validate_refresh_token(refresh_token)
    user_id = token_data["user_id"]
    
    access_token_expires = timedelta(minutes=APP_ACCESS_TOKEN_EXPIRE_MINUTES)

    # Get role
    user_role = await UserModel.get_user_info(user_id)
    
    access_token = create_access_token(
        data={"sub": user_id, "role": user_role['role']},
        expires_delta=access_token_expires
    )
    new_refresh_token = create_refresh_token()
    refresh_token_expires = datetime.now(ZoneInfo("Asia/Bangkok")) + timedelta(days=APP_REFRESH_TOKEN_EXPIRE_DAYS)
    
    store_refresh_token(user_id, new_refresh_token, refresh_token_expires)

    # Set CSRF token
    response.set_cookie(
        key="csrf_token",
        value=generate_csrf_token(),
        httponly=False,  
        secure=True,
        samesite="None",
        domain=APP_CSRF_DOMAIN,
        path="/"
    )
    
    # Set cookies
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="None",
        domain=APP_CSRF_DOMAIN,
        max_age=int(access_token_expires.total_seconds()),
        path="/"
    )
    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=True,
        samesite="None",
        domain=APP_CSRF_DOMAIN,
        max_age=APP_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/"
    )
    
    logger.info(f"Issued new tokens for user: {user_id}")
    return {"message": "Token refreshed successfully"}


@router.get("/me", response_model=dict)
async def get_me(current_user: str = Depends(get_current_user)):
    """
    Lấy thông tin người dùng hiện tại dựa trên token.
    """
    return {"username": current_user}

@router.get("/sso/redirect", response_model=dict)
async def get_sso_redirect():
    """
    Lấy URL chuyển hướng để bắt đầu quá trình SSO.
    """
    try:
        sso = AppotaSSO()
        redirect_uri = sso.get_redirect_url()
        if not redirect_uri:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to obtain redirect URL")
        return {"redirect_uri": redirect_uri}
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to fetch redirect URL: {str(e)}")
    
@router.post("/logout", response_model=dict)
async def logout(
    response: Response,
    current_user: str = Depends(get_current_user)
):
    """
    Đăng xuất người dùng, xóa cookies và vô hiệu hóa refresh token.
    """

    logger.debug(f"Logging out user: {current_user}")
    delete_refresh_token(current_user) 
    
    # Clear CSRF token
    response.delete_cookie(
        key="csrf_token",
        path="/",
        httponly=False,
        secure=True,
        samesite="None",
        domain=APP_CSRF_DOMAIN,
    )

    # Clear access and refresh tokens
    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=True,
        samesite="None",
        domain=APP_CSRF_DOMAIN,
    )
    response.delete_cookie(
        key="refresh_token",
        path="/",
        httponly=True,
        secure=True,
        samesite="None",
        domain=APP_CSRF_DOMAIN,
    )
    logger.info(f"User logged out: {current_user}")
    return {"message": "Logout successful"}