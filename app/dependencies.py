from fastapi import Depends, HTTPException, status, Cookie
from fastapi.security import OAuth2PasswordBearer, HTTPBearer, HTTPAuthorizationCredentials
from app.utils.database import get_mysql_connection
from app.services.user_service import get_user_role
from jose import JWTError, jwt
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Optional
import secrets
import hashlib
from config import APP_SECRET_KEY, APP_ALGORITHM, APP_ACCESS_TOKEN_EXPIRE_MINUTES

import logging

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)

logger = logging.getLogger(__name__)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

security = HTTPBearer()

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(ZoneInfo("Asia/Bangkok")) + expires_delta
    else:
        expire = datetime.now(ZoneInfo("Asia/Bangkok")) + timedelta(minutes=APP_ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, APP_SECRET_KEY, algorithm=APP_ALGORITHM)
    return encoded_jwt

def verify_jwt(credentials: HTTPAuthorizationCredentials = Depends(security)):
    access_token = credentials.credentials
    logger.debug(f"Verifying JWT: {access_token}")
    if not access_token:
        logger.warning("No access token provided")
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(access_token, APP_SECRET_KEY, algorithms=[APP_ALGORITHM])
        return payload  # Trả về thông tin trong token nếu cần
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")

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
        try:
            logger.debug(f"Inserting refresh_token: user={user_id}, hash={token_hash}, expires_at={expires_at.isoformat()}")
            cursor.execute(query, (user_id, token_hash, expires_at))
        except Exception as sql_error:
            logger.error(f"❌ SQL execution failed: {sql_error}")
            raise
        conn.commit()
        logger.debug(f"Refresh token committed to DB for user {user_id}, hash = {token_hash}")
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
        logger.debug(f"Validating refresh token: {token}")
        token_hash = hash_refresh_token(token)
        logger.debug(f"Hashed refresh token: {token_hash}")
        query = """
        SELECT user_id, expires_at
        FROM refresh_tokens
        WHERE token_hash = %s
        """
        cursor.execute(query, (token_hash,))
        token_data = cursor.fetchone()
        if not token_data:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        
        logger.debug(f"Found refresh token record: {token_data}")

        expires_at = token_data["expires_at"]
        if expires_at.tzinfo is None:
            logger.debug("expires_at is naive datetime, attaching timezone Asia/Bangkok")
            expires_at = expires_at.replace(tzinfo=ZoneInfo("Asia/Bangkok"))

        now = datetime.now(ZoneInfo("Asia/Bangkok"))
        logger.debug(f"Current time: {now.isoformat()}, Token expires at: {expires_at.isoformat()}")

        if now > expires_at:
            logger.warning("Refresh token expired")
            raise HTTPException(status_code=401, detail="Refresh token expired")
        
        # Invalidate the used refresh token
        cursor.execute("DELETE FROM refresh_tokens WHERE token_hash = %s", (token_hash,))
        conn.commit()
        logger.debug("Deleted refresh token after validation")
        
        return {"user_id": token_data["user_id"]}
    except Exception as e:
        logger.error(f"Failed to validate refresh token: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to validate refresh token")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

def delete_refresh_token(username: str):
    conn = None
    try:
        conn = get_mysql_connection()
        cursor = conn.cursor()
        
        # Delete refresh token from database
        query = "DELETE FROM refresh_tokens WHERE user_id = %s"
        cursor.execute(query, (username,))
        conn.commit()
    except Exception as e:
        logger.error(f"Failed to logout user {username}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to logout")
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
    mysql_conn = get_mysql_connection()

