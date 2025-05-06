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