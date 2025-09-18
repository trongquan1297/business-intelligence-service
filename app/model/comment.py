from mysql.connector import Error as MySQLError
from fastapi import HTTPException
from app.utils.sqs_client import sqs_client
from app.utils.database import get_mysql_connection
from app.schemas.comment import ResourceType
from typing import List, Dict
import logging
import re
import boto3

logger = logging.getLogger(__name__)
logging.getLogger('boto3').setLevel(logging.CRITICAL)
logging.getLogger('botocore').setLevel(logging.CRITICAL)
logging.getLogger('nose').setLevel(logging.CRITICAL)
logging.getLogger('s3transfer').setLevel(logging.CRITICAL)
logging.getLogger('urllib3').setLevel(logging.CRITICAL)

class CommentModel:
    @staticmethod
    async def create_comment(comment_data: dict, current_user: str) -> int:
        """
        Create a new comment for a resource. Only users with view access can comment.
        Returns the ID of the created comment.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)

            resource_type = comment_data["resource_type"]
            resource_id = comment_data["resource_id"]
            content = comment_data["content"]
            # Extract @username tags
            tagged_usernames = set(re.findall(r'@([a-zA-Z0-9_]{1,20})', content))
            tagged_usernames.discard(current_user)  # Prevent self-tagging

            # Validate resource_type
            if resource_type not in [ResourceType.dashboard]:
                raise HTTPException(status_code=400, detail="Invalid resource type. Only 'dashboard' is supported currently.")
            
            # Convert resource_type to string for database storage
            resource_type_str = resource_type.value if isinstance(resource_type, ResourceType) else str(resource_type)
            
            # Validate tagged usernames
            valid_tags = []
            if tagged_usernames:
                format_string = ','.join(['%s'] * len(tagged_usernames))
                query = f"SELECT username FROM users WHERE username IN ({format_string})"
                cursor.execute(query, list(tagged_usernames))
                valid_tags = [row['username'] for row in cursor.fetchall()]
                invalid_tags = tagged_usernames - set(valid_tags)
                if invalid_tags:
                    logger.warning(f"Invalid usernames tagged: {invalid_tags}")
                    raise HTTPException(status_code=400, detail=f"Invalid usernames: {', '.join(invalid_tags)}")

            # Check if resource exists and user has view access
            if resource_type == ResourceType.dashboard:
                query = """
                SELECT id FROM dashboards
                WHERE id = %s
                AND (
                    owner = %s
                    OR EXISTS (
                        SELECT 1 FROM shared
                        WHERE resource_type = 'dashboard'
                        AND resource_id = %s
                        AND shared_with = %s
                    )
                )
                """
                cursor.execute(query, (resource_id, current_user, resource_id, current_user))
                if not cursor.fetchone():
                    raise HTTPException(status_code=404, detail="Dashboard not found or unauthorized")
            # Add elif for 'note' when implemented

            # Insert comment
            query = """
            INSERT INTO comments (resource_type, resource_id, username, content, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """
            values = (
                resource_type_str,  # Use the string value
                resource_id,
                current_user,
                comment_data["content"]
            )
            cursor.execute(query, values)

            comment_id = cursor.lastrowid

            # Insert tags and notifications
            for tagged_username in valid_tags:
                logger.info(f"Tagging {tagged_username} in comment {comment_id}")
                cursor.execute(
                    "INSERT INTO comment_tags (comment_id, tagged_username) VALUES (%s, %s)",
                    (comment_id, tagged_username)
                )
                cursor.execute(
                    """
                    INSERT INTO notifications (username, type, comment_id)
                    VALUES (%s, %s, %s)
                    """,
                    (tagged_username, 'tagged', comment_id)
                )
                notification_id = cursor.lastrowid
                cursor.execute(
                    """
                    SELECT id, username, type, comment_id, created_at, is_read
                    FROM notifications
                    WHERE id = %s
                    """,
                    (notification_id,)
                )
                
                notification = cursor.fetchone()
                cursor.execute(
                    """
                    SELECT avatar_url
                    FROM users
                    WHERE username = %s
                    """,
                    (current_user,)
                )
                avatar_url = cursor.fetchone()
                # Push to SQS
                await sqs_client.send_message({
                    "notification_id": notification['id'],
                    "username": notification['username'],
                    "type": notification['type'],
                    "resource_type": resource_type_str,
                    "resource_id": resource_id,
                    "triggered_by": current_user,
                    "triggered_by_avatar_url": avatar_url['avatar_url'],
                    "comment_id": notification['comment_id'],
                    "created_at": notification['created_at'].isoformat(),
                    "is_read": bool(notification['is_read'])
                })
            conn.commit()

            logger.info(f"Created comment {comment_id} for {resource_type_str} {resource_id} by {current_user}")
            return comment_id
        except MySQLError as e:
            logger.error(f"Failed to create comment: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to create comment: {str(e)}")
        finally:
            if conn:
                cursor.close()
                conn.close()

    @staticmethod
    def delete_comment(comment_id: int, current_user: str) -> bool:
        """
        Delete a comment by ID. Only the comment author can delete.
        Returns True if deleted, False if comment not found.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor()

            # Check if comment exists and user is author
            cursor.execute("SELECT username FROM comments WHERE id = %s", (comment_id,))
            comment = cursor.fetchone()
            if not comment:
                raise HTTPException(status_code=404, detail="Comment not found")
            if comment[0] != current_user:
                raise HTTPException(status_code=403, detail="Only the comment author can delete the comment")

            query = """
            DELETE FROM comments
            WHERE id = %s
            """
            cursor.execute(query, (comment_id,))
            conn.commit()

            if cursor.rowcount == 0:
                return False
            logger.info(f"Deleted comment {comment_id} by {current_user}")
            return True
        except MySQLError as e:
            logger.error(f"Failed to delete comment {comment_id}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to delete comment: {str(e)}")
        finally:
            if conn:
                cursor.close()
                conn.close()

    @staticmethod
    def get_comments(resource_type: str, resource_id: int) -> list:
        """
        Retrieve all comments for a resource, ordered by created_at DESC.
        Returns a list of comment dictionaries.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)

            query = """
            SELECT c.id, c.username, c.content, c.created_at, u.avatar_url
            FROM comments as c
            LEFT JOIN users as u ON c.username = u.username
            WHERE resource_type = %s AND resource_id = %s
            ORDER BY created_at DESC
            """
            cursor.execute(query, (resource_type, resource_id))
            comments = cursor.fetchall()
            return comments
        except MySQLError as e:
            logger.error(f"Failed to fetch comments for {resource_type} {resource_id}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to fetch comments: {str(e)}")
        finally:
            if conn:
                cursor.close()
                conn.close()
    @staticmethod
    async def get_notifications(username: str) -> List[Dict]:
        """
        Retrieve notifications for a user (unread and recent read within 30 days).
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Mark notifications as read
            cursor.execute(
                "UPDATE notifications SET is_read = 1 WHERE username = %s AND is_read = 0",
                (username,)
            )
            
            # Retrieve notifications
            query = """
            SELECT n.id, n.username, n.type,c.resource_type,c.resource_id, c.username as triggerd_by, u.avatar_url, n.comment_id, n.created_at, n.is_read
            FROM notifications n
            LEFT JOIN comments c ON n.comment_id = c.id
            LEFT JOIN users u ON c.username = u.username
            WHERE n.username = %s
            AND (n.is_read = 0 OR n.created_at >= NOW() - INTERVAL 30 DAY)
            ORDER BY n.created_at DESC
            """
            cursor.execute(query, (username,))
            notifications = cursor.fetchall()
            
            conn.commit()
            
            logger.info(f"Retrieved {len(notifications)} notifications for user {username}")
            return [
                {
                    "id": n['id'],
                    "username": n['username'],
                    "type": n['type'],
                    "resource_type": n['resource_type'],
                    "resource_id": n['resource_id'],
                    "triggered_by": n['triggerd_by'],
                    "triggered_by_avatar_url": n['avatar_url'],
                    "comment_id": n['comment_id'],
                    "created_at": n['created_at'],
                    "is_read": bool(n['is_read'])
                }
                for n in notifications
            ]
        except MySQLError as e:
            logger.error(f"Failed to retrieve notifications for user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve notifications")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()