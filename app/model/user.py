from app.utils.database import get_mysql_connection
from mysql.connector import Error as MySQLError
from fastapi import HTTPException, status
import bcrypt
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)
logging.getLogger('boto3').setLevel(logging.CRITICAL)
logging.getLogger('botocore').setLevel(logging.CRITICAL)
logging.getLogger('nose').setLevel(logging.CRITICAL)
logging.getLogger('s3transfer').setLevel(logging.CRITICAL)
logging.getLogger('urllib3').setLevel(logging.CRITICAL)

class UserModel:
    @staticmethod
    def check_superadmin(username: str) -> bool:
        """
        Check if user has superadmin role.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = """
            SELECT 1
            FROM user_roles ur
            JOIN roles r ON ur.role_id = r.id
            WHERE ur.username = %s AND r.role_name = 'superadmin'
            LIMIT 1
            """
            cursor.execute(query, (username,))
            is_superadmin = cursor.fetchone() is not None

            return is_superadmin
        except MySQLError as e:
            logger.error(f"Failed to check superadmin for user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to verify authorization")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()
    @staticmethod
    async def search_users(query: str) -> List[str]:
        """
        Tìm kiếm người dùng theo username trong bảng users.
        Trả về danh sách username khớp với query.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Case-insensitive search with LIKE
            search_pattern = f"%{query}%"
            query_sql = """
            SELECT username, avatar_url
            FROM users
            WHERE active = 1 AND username LIKE %s
            ORDER BY username
            LIMIT 10
            """
            cursor.execute(query_sql, (search_pattern,))
            users = cursor.fetchall()

            logger.info(f"UserModel: Found {len(users)} users for query '{query}'")
            return users
        except Exception as e:
            logger.error(f"UserModel: Failed to search users: {str(e)}")
            raise
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_user_info(username: str) -> dict:
        """
        Lấy thông tin người dùng theo username.
        Trả về một dictionary chứa thông tin người dùng.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            query_sql = """
            SELECT u.username, u.email, u.active, u.avatar_url, r.role_name AS role
            FROM users u
            LEFT JOIN user_roles ur ON u.username = ur.username
            LEFT JOIN roles r ON ur.role_id = r.id
            WHERE u.username = %s
            """
            cursor.execute(query_sql, (username,))
            user_info = cursor.fetchone()

            if not user_info:
                logger.warning(f"UserModel: User not found for username '{username}'")
                raise Exception("User not found")
            return user_info
        except Exception as e:
            logger.error(f"UserModel: Failed to retrieve user info: {str(e)}")
            raise
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def create_user(
        username: str,
        password: str,
        email: Optional[str],
        active: bool,
        is_admin: str
    ) -> Dict:
        """
        Create a new user.
        """
        conn = None
        is_superadmin = UserModel.check_superadmin(is_admin)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {is_admin}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            # Hash the password
            hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode()

            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = """
            INSERT INTO users (username, password, email, active)
            VALUES (%s, %s, %s, %s)
            """
            cursor.execute(query, (username, hashed_password, email, active))
            conn.commit()
            logger.info(f"Created user {username}")
            return {
                "username": username,
                "email": email,
                "active": active,
                "avatar_url": None
            }
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                logger.warning(f"User creation failed: {username} or {email} already exists")
                raise HTTPException(status_code=400, detail="Username or email already exists")
            logger.error(f"Failed to create user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to create user")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_user_by_username(username: str) -> Optional[Dict]:
        """
        Retrieve user by username.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "SELECT username, email, active, avatar_url FROM users WHERE username = %s"
            cursor.execute(query, (username,))
            user = cursor.fetchone()
            return user
        except MySQLError as e:
            logger.error(f"Failed to retrieve user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve user")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def update_user(
        username: str,
        password: Optional[str],
        active: Optional[bool],
        is_admin: str
    ) -> Dict:
        """
        Update user's password and/or active status.
        Only superadmin can update users.
        """
        # Check if current user is superadmin
        is_superadmin = UserModel.check_superadmin(is_admin)
        if not is_superadmin:
            logger.warning(f"Unauthorized user update attempt by user {is_admin}")
            raise HTTPException(status_code=403, detail="Superadmin access required")

        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Define allowed columns and their values
            allowed_updates = {}
            if password is not None:
                hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode()
                allowed_updates['password'] = hashed_password
            if active is not None:
                allowed_updates['active'] = active
            
            if not allowed_updates:
                logger.warning(f"No changes provided for user update: {username}")
                raise HTTPException(status_code=400, detail="No changes provided")
            
            # Build the query using only allowed columns
            set_clause = ", ".join(f"{col} = %s" for col in allowed_updates.keys())
            query = f"UPDATE users SET {set_clause} WHERE username = %s"
            
            # Prepare parameters in the correct order
            params = list(allowed_updates.values()) + [username]
            
            logger.info(f"Executing query: {query} with params: {params}")
            cursor.execute(query, params)
            
            if cursor.rowcount == 0:
                logger.warning(f"User not found for update: {username}")
                raise HTTPException(status_code=404, detail="User not found")
            
            conn.commit()
            
            # Retrieve updated user
            user = await UserModel.get_user_by_username(username)
            logger.info(f"Updated user {username}")
            return user
        except MySQLError as e:
            logger.error(f"Failed to update user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to update user")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def delete_user(username: str, is_admin: str) -> None:
        """
        Delete a user if not referenced in user_roles or group_members.
        """
        conn = None
        is_superadmin =  UserModel.check_superadmin(is_admin)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {is_admin}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Delete user
            query = "DELETE FROM users WHERE username = %s"
            cursor.execute(query, (username,))
            if cursor.rowcount == 0:
                logger.warning(f"User not found for deletion: {username}")
                raise HTTPException(status_code=404, detail="User not found")
            
            conn.commit()
            # Also delete from dataset_permissions if exists
            cursor.execute("""
                            DELETE FROM dataset_permissions
                            WHERE entity_type = 'user' AND entity_id = %s
                    """, (username,))
            conn.commit()

            logger.info(f"Deleted user {username}")
        except MySQLError as e:
            logger.error(f"Failed to delete user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to delete user")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()
    @staticmethod
    async def get_all_users(is_admin: str) -> List[Dict]:
        """
        Lấy danh sách tất cả user từ database.
        """
        conn = None
        is_superadmin =  UserModel.check_superadmin(is_admin)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {is_admin}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT username, email, active, avatar_url FROM users")
            users = cursor.fetchall()
            
            cursor.close()
            conn.close()
            return users
        except Exception as e:
            logger.error(f"Failed to get all users: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to get all users")
        
    @staticmethod
    async def update_avatar_url(avatar_url: str, username: str) -> None:
        """
        Cập nhật avatar_url của người dùng.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "UPDATE users SET avatar_url = %s WHERE username = %s"
            cursor.execute(query, (avatar_url, username))
            conn.commit()
            logger.info(f"Updated avatar URL for user {username}")
        except MySQLError as e:
            logger.error(f"Failed to update avatar URL for user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to update avatar URL")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def grant_role(
        username: str,
        role_name: str,
        is_admin: str
    ) -> None:
        """
        Cấp quyền cho người dùng.
        """
        conn = None
        is_superadmin = UserModel.check_superadmin(is_admin)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {is_admin}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Get role ID
            cursor.execute("SELECT id FROM roles WHERE role_name = %s", (role_name,))
            role = cursor.fetchone()
            if not role:
                logger.warning(f"Role not found for granting: {role_name}")
                raise HTTPException(status_code=404, detail="Role not found")
            
            role_id = role['id']
            
            # Insert into user_roles
            query = "INSERT INTO user_roles (username, role_id) VALUES (%s, %s)"
            cursor.execute(query, (username, role_id))
            conn.commit()
            
            logger.info(f"Granted role {role_name} to user {username}")
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                raise HTTPException(status_code=400, detail="Role already grants to user")
            logger.error(f"Failed to grant role {role_name} to user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to grant role")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

