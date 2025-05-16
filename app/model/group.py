from app.utils.database import get_mysql_connection
from mysql.connector import Error as MySQLError
from fastapi import HTTPException, status
from app.model.role import RoleModel
import logging
from typing import Dict, List

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)

logger = logging.getLogger(__name__)

class GroupModel:
    @staticmethod
    def check_admin_group(username: str, group_id: int) -> bool:
        """
        Check if user has admin role in group.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = """
            SELECT 1
            FROM group_members 
            WHERE username = %s AND group_id = %s AND is_admin = 1
            LIMIT 1
            """
            cursor.execute(query, (username,group_id))
            is_admin_group = cursor.fetchone() is not None
            logger.info(f"Checked admin group for user {username}: {'yes' if is_admin_group else 'no'}")
            return is_admin_group
        except MySQLError as e:
            logger.error(f"Failed to check admin group for user {username}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to verify authorization")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def create_group(name: str, username: str) -> Dict:
        """
        Create a new group.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(username)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {username}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "INSERT INTO `groups` (name) VALUES (%s)"
            cursor.execute(query, (name,))
            conn.commit()
            group_id = cursor.lastrowid
            logger.info(f"Created group {name} with id {group_id}")
            return {"id": group_id, "name": name}
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                logger.warning(f"Group creation failed: {name} already exists")
                raise HTTPException(status_code=400, detail=f"Group '{name}' already exists")
            logger.error(f"Failed to create group {name}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to create group")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def delete_group(group_id: int, username: str) -> None:
        """
        Delete a group if not referenced in group_members or dataset_permissions.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(username)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {username}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Check dependencies
            # query = """
            # SELECT 1 FROM (
            #     SELECT group_id FROM group_members WHERE group_id = %s
            #     UNION
            #     SELECT entity_id FROM dataset_permissions WHERE entity_type = 'group' AND entity_id = %s
            # ) AS dependencies LIMIT 1
            # """
            # cursor.execute(query, (group_id, group_id))
            # if cursor.fetchone():
            #     logger.warning(f"Cannot delete group id {group_id}: referenced in group_members or dataset_permissions")
            #     raise HTTPException(status_code=400, detail="Cannot delete group with members or permissions")
            
            # Delete group
            query = "DELETE FROM `groups` WHERE id = %s"
            cursor.execute(query, (group_id,))
            if cursor.rowcount == 0:
                logger.warning(f"Group not found for deletion: id {group_id}")
                raise HTTPException(status_code=404, detail="Group not found")
            conn.commit()
            logger.info(f"Deleted group id {group_id}")
        except MySQLError as e:
            logger.error(f"Failed to delete group id {group_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to delete group")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def add_member(group_id: int, username: str, current_user: str) -> None:
        """
        Add a user to a group.
        """
        conn = None
        is_admin = GroupModel.check_admin_group(current_user, group_id)
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not any([is_admin, is_superadmin]):
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin or admin group access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Verify group exists
            cursor.execute("SELECT 1 FROM `groups` WHERE id = %s", (group_id,))
            if not cursor.fetchone():
                logger.warning(f"Group not found: id {group_id}")
                raise HTTPException(status_code=404, detail="Group not found")
            
            # Verify user exists
            cursor.execute("SELECT 1 FROM users WHERE username = %s", (username,))
            if not cursor.fetchone():
                logger.warning(f"User not found: {username}")
                raise HTTPException(status_code=404, detail="User not found")
            
            # Add member
            query = "INSERT INTO group_members (group_id, username) VALUES (%s, %s)"
            cursor.execute(query, (group_id, username))
            conn.commit()
            logger.info(f"Added user {username} to group id {group_id}")
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                logger.warning(f"User {username} already in group id {group_id}")
                raise HTTPException(status_code=400, detail="User already in group")
            logger.error(f"Failed to add user {username} to group id {group_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to add group member")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def remove_member(group_id: int, username: str, current_user) -> None:
        """
        Remove a user from a group.
        """
        conn = None
        is_admin = GroupModel.check_admin_group(current_user, group_id)
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not any([is_admin, is_superadmin]):
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin or admin group access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Verify group exists
            cursor.execute("SELECT 1 FROM `groups` WHERE id = %s", (group_id,))
            if not cursor.fetchone():
                logger.warning(f"Group not found: id {group_id}")
                raise HTTPException(status_code=404, detail="Group not found")
            
            # Remove member
            query = "DELETE FROM group_members WHERE group_id = %s AND username = %s"
            cursor.execute(query, (group_id, username))
            if cursor.rowcount == 0:
                logger.warning(f"User {username} not found in group id {group_id}")
                raise HTTPException(status_code=404, detail="User not found in group")
            conn.commit()
            logger.info(f"Removed user {username} from group id {group_id}")
        except MySQLError as e:
            logger.error(f"Failed to remove user {username} from group id {group_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to remove group member")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_groups(username: str) -> List[Dict]:
        """
        Get all groups
        """
        conn = None
        
        try:
            is_superadmin =  RoleModel.check_superadmin(username)
            if is_superadmin:
                conn = get_mysql_connection()
                cursor = conn.cursor(dictionary=True)
                query = """
                SELECT * FROM `groups`
                """
                logger.info(f"Superadmin {username} is accessing all groups")
                cursor.execute(query)
                groups = cursor.fetchall()
                logger.info(f"Retrieved groups {groups}")
            else:
                query_admin_groups = """
                SELECT id, name
                FROM groups as g
                JOIN group_members as gm ON g.id = gm.group_id
                WHERE gm.username = %s AND is_admin = 1
                """
                cursor.execute(query_admin_groups)
                groups = cursor.fetchall()
                logger.info(f"Retrieved groups {groups}")
            return groups
        except MySQLError as e:
            logger.error(f"Failed to get groups for user: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to get groups")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_group_members(group_id: int, username: str) -> List[Dict]:
        """
        Get all members of a group
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(username)
        groups = await GroupModel.get_groups(username)
        if not is_superadmin or not groups or group_id not in [group['id'] for group in groups]:
            logger.warning(f"Unauthorized access to group members for group id {group_id}")
            raise HTTPException(status_code=403, detail="Superadmin or admin group access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = """
            SELECT u.username, u.avatar_url, gm.is_admin
            FROM group_members gm
            JOIN users u ON gm.username = u.username
            WHERE gm.group_id = %s
            """
            cursor.execute(query, (group_id,))
            members = cursor.fetchall()
            logger.info(f"Retrieved group members {members}")
            return members
        except MySQLError as e:
            logger.error(f"Failed to get group members for user: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to get group members")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def update_group(group_id: int, username: str, is_admin: bool, current_user: str) -> None:
        """
        Set a user as admin of a group.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin or admin group access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Verify group exists
            cursor.execute("SELECT 1 FROM `groups` WHERE id = %s", (group_id,))
            if not cursor.fetchone():
                logger.warning(f"Group not found: id {group_id}")
                raise HTTPException(status_code=404, detail="Group not found")
            
            # Verify user exists
            cursor.execute("SELECT 1 FROM users WHERE username = %s", (username,))
            if not cursor.fetchone():
                logger.warning(f"User not found: {username}")
                raise HTTPException(status_code=404, detail="User not found")
            
            # Set admin
            query = "UPDATE group_members SET is_admin = %s WHERE group_id = %s AND username = %s"
            cursor.execute(query, (is_admin, group_id, username))
            if cursor.rowcount == 0:
                logger.warning(f"User {username} not found in group id {group_id}")
                raise HTTPException(status_code=404, detail="User not found in group")
            conn.commit()
            logger.info(f"Set user {username} as admin of group id {group_id}")
        except MySQLError as e:
            logger.error(f"Failed to set user {username} as admin of group id {group_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to set group admin")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    
