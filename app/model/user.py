from app.utils.database import get_mysql_connection
import logging
from typing import List

logger = logging.getLogger(__name__)

class UserModel:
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
            SELECT u.username, u.avatar_url, u.email, r.role_name AS role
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

            logger.info(f"UserModel: Retrieved info for user '{username}'")
            return user_info
        except Exception as e:
            logger.error(f"UserModel: Failed to retrieve user info: {str(e)}")
            raise
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()