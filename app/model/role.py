from app.utils.database import get_mysql_connection
from mysql.connector import Error as MySQLError
from fastapi import HTTPException, status
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)
logging.getLogger('boto3').setLevel(logging.CRITICAL)
logging.getLogger('botocore').setLevel(logging.CRITICAL)
logging.getLogger('nose').setLevel(logging.CRITICAL)
logging.getLogger('s3transfer').setLevel(logging.CRITICAL)
logging.getLogger('urllib3').setLevel(logging.CRITICAL)

class RoleModel:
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
    async def create_role(role_name: str, username: str) -> Dict:
        """
        Create a new role.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(username)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {username}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "INSERT INTO roles (role_name) VALUES (%s)"
            cursor.execute(query, (role_name,))
            conn.commit()
            role_id = cursor.lastrowid
            logger.info(f"Created role {role_name} with id {role_id}")
            return {"id": role_id, "role_name": role_name}
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                logger.warning(f"Role creation failed: {role_name} already exists")
                raise HTTPException(status_code=400, detail=f"Role '{role_name}' already exists")
            logger.error(f"Failed to create role {role_name}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to create role")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_role(role_id: int, current_user: str) -> Dict:
        """
        Retrieve a role by ID.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "SELECT id, role_name FROM roles WHERE id = %s"
            cursor.execute(query, (role_id,))
            role = cursor.fetchone()
            if not role:
                logger.warning(f"Role not found: id {role_id}")
                raise HTTPException(status_code=404, detail="Role not found")
            logger.info(f"Retrieved role: {role['role_name']} (id {role_id})")
            return role
        except MySQLError as e:
            logger.error(f"Failed to retrieve role id {role_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve role")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_all_roles(current_user: str) -> List[Dict]:
        """
        Retrieve all roles.
        """
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "SELECT id, role_name FROM roles"
            cursor.execute(query)
            roles = cursor.fetchall()
            logger.info(f"Retrieved {len(roles)} roles")
            return roles
        except MySQLError as e:
            logger.error(f"Failed to retrieve roles: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve roles")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def update_role(role_id: int, role_name: str, username: str) -> Dict:
        """
        Update a role's name.
        """
        conn = None
        is_superadmin = await RoleModel.check_superadmin(username)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {username}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            query = "UPDATE roles SET role_name = %s WHERE id = %s"
            cursor.execute(query, (role_name, role_id))
            if cursor.rowcount == 0:
                logger.warning(f"Role not found for update: id {role_id}")
                raise HTTPException(status_code=404, detail="Role not found")
            conn.commit()
            logger.info(f"Updated role id {role_id} to {role_name}")
            return {"id": role_id, "role_name": role_name}
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                logger.warning(f"Role update failed: {role_name} already exists")
                raise HTTPException(status_code=400, detail=f"Role '{role_name}' already exists")
            logger.error(f"Failed to update role id {role_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to update role")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def delete_role(role_id: int, username: str) -> None:
        """
        Delete a role if not assigned to any user.
        """
        conn = None
        is_superadmin = RoleModel.check_superadmin(username)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {username}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Check if role is assigned
            query = "SELECT 1 FROM user_roles WHERE role_id = %s LIMIT 1"
            cursor.execute(query, (role_id,))
            if cursor.fetchone():
                logger.warning(f"Cannot delete role id {role_id}: assigned to users")
                raise HTTPException(status_code=400, detail="Cannot delete role assigned to users")
            
            # Delete role
            query = "DELETE FROM roles WHERE id = %s"
            cursor.execute(query, (role_id,))
            if cursor.rowcount == 0:
                logger.warning(f"Role not found for deletion: id {role_id}")
                raise HTTPException(status_code=404, detail="Role not found")
            conn.commit()
            logger.info(f"Deleted role id {role_id}")
        except MySQLError as e:
            logger.error(f"Failed to delete role id {role_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to delete role")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()