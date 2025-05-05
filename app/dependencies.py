from fastapi import Depends, HTTPException, status, Cookie
from fastapi.security import OAuth2PasswordBearer
from app.utils.database import get_clickhouse_client, get_mysql_connection
from app.services.user_service import get_user_role
from jose import JWTError, jwt
from datetime import datetime, timedelta
from typing import Optional
import secrets
import hashlib
from config import APP_SECRET_KEY, APP_ALGORITHM, APP_ACCESS_TOKEN_EXPIRE_MINUTES

import logging

logger = logging.getLogger(__name__)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

# def get_current_user(token: str = Depends(oauth2_scheme)):
#     if not token:
#         raise HTTPException(status_code=401, detail="Invalid token")
#     return token

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=APP_ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, APP_SECRET_KEY, algorithm=APP_ALGORITHM)
    return encoded_jwt

async def get_current_user(access_token: Optional[str] = Cookie(None)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not access_token:
        logger.warning("No access token provided in cookie")
        raise credentials_exception
    try:
        payload = jwt.decode(access_token, APP_SECRET_KEY, algorithms=[APP_ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            logger.warning("Access token missing 'sub' claim")
            raise credentials_exception
        return username
    except JWTError as e:
        logger.warning(f"Invalid access token: {str(e)}")
        raise credentials_exception
    
def create_refresh_token() -> str:
    return secrets.token_urlsafe(32)

def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def store_refresh_token(user_id: str, token: str, expires_at: datetime):
    conn = None
    try:
        conn = get_mysql_connection()
        cursor = conn.cursor()
        token_hash = hash_refresh_token(token)
        query = """
        INSERT INTO refresh_tokens (user_id, token_hash, expires_at)
        VALUES (%s, %s, %s)
        """
        cursor.execute(query, (user_id, token_hash, expires_at))
        conn.commit()
        logger.info(f"Stored refresh token for user {user_id}")
    except Exception as e:
        logger.error(f"Failed to store refresh token: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to store refresh token")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

def validate_refresh_token(token: str) -> dict:
    conn = None
    try:
        conn = get_mysql_connection()
        cursor = conn.cursor(dictionary=True)
        token_hash = hash_refresh_token(token)
        query = """
        SELECT user_id, expires_at
        FROM refresh_tokens
        WHERE token_hash = %s
        """
        cursor.execute(query, (token_hash,))
        token_data = cursor.fetchone()
        if not token_data:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        if datetime.utcnow() > token_data["expires_at"]:
            raise HTTPException(status_code=401, detail="Refresh token expired")
        
        # Invalidate the used refresh token
        cursor.execute("DELETE FROM refresh_tokens WHERE token_hash = %s", (token_hash,))
        conn.commit()
        
        # # Fetch user info for avatar_url
        cursor.execute("SELECT avatar_url FROM users WHERE username = %s", (token_data["user_id"],))
        user = cursor.fetchone()
        avatar_url = user.get("avatar_url") if user else None
        
        return {"user_id": token_data["user_id"], "avatar_url": avatar_url}
    except Exception as e:
        logger.error(f"Failed to validate refresh token: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to validate refresh token")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

def get_admin_user(username: str = Depends(get_current_user)):
    role = get_user_role(username)
    if role != "superadmin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return username

def init_clients():
    global clickhouse_client, mysql_conn
    clickhouse_client = get_clickhouse_client()
    mysql_conn = get_mysql_connection()

