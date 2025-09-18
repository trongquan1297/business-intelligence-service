from fastapi import HTTPException
from app.utils.database import get_mysql_connection
from mysql.connector import Error as MySQLError
from app.model.role import RoleModel
from typing import List, Dict
import logging

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)

logger = logging.getLogger(__name__)
logging.getLogger('boto3').setLevel(logging.CRITICAL)
logging.getLogger('botocore').setLevel(logging.CRITICAL)
logging.getLogger('nose').setLevel(logging.CRITICAL)
logging.getLogger('s3transfer').setLevel(logging.CRITICAL)
logging.getLogger('urllib3').setLevel(logging.CRITICAL)


class DatasetModel:
    @staticmethod
    def create_dataset(database: str, table_name: str, schema_name: str) -> int:
        """
        Insert a new dataset into the datasets table.
        Returns the ID of the created dataset.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor()

            query = """
            INSERT INTO datasets (`database`, table_name, schema_name)
            VALUES (%s, %s, %s)
            """
            values = (database, table_name, schema_name)
            cursor.execute(query, values)
            conn.commit()

            dataset_id = cursor.lastrowid
            return dataset_id
        except MySQLError as e:
            raise HTTPException(status_code=500, detail=f"Failed to create dataset: {str(e)}")
        finally:
            if conn:
                cursor.close()
                conn.close()

    @staticmethod
    def get_all_datasets(current_user: str) -> List[Dict]:
        """
        Retrieve all datasets from the datasets table.
        Returns a list of dictionaries with id, database, table_name, and schema_name.
        """
        conn = None

        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)

            is_superadmin = RoleModel.check_superadmin(current_user)
            if is_superadmin:
                query = """
                SELECT id, `database`, table_name, schema_name
                FROM datasets
                """
                cursor.execute(query)
            else:
                # Return all datasets that user has access to
                query = """
                SELECT id, `database`, table_name, schema_name
                FROM datasets
                WHERE id IN (
                    SELECT dataset_id FROM dataset_permissions
                    WHERE entity_type = 'user' AND entity_id = %s
                    OR entity_type = 'group' AND entity_id IN (
                        SELECT name FROM `groups` as g
                        JOIN group_members as gm ON g.id = gm.group_id
                        WHERE gm.username = %s
                    )
                )
                """
                cursor.execute(query, (current_user,current_user))
            datasets = cursor.fetchall()
            return datasets
        except MySQLError as e:
            raise HTTPException(status_code=500, detail=f"Failed to fetch datasets: {str(e)}")
        finally:
            if conn:
                cursor.close()
                conn.close()

    @staticmethod
    def delete_dataset(dataset_id: int) -> bool:
        """
        Delete a dataset from the datasets table by ID.
        Returns True if deleted, False if dataset not found.
        """
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor()

            query = """
            DELETE FROM datasets
            WHERE id = %s
            """
            cursor.execute(query, (dataset_id,))
            conn.commit()

            if cursor.rowcount == 0:
                return False
            return True
        except MySQLError as e:
            raise HTTPException(status_code=500, detail=f"Failed to delete dataset: {str(e)}")
        finally:
            if conn:
                cursor.close()
                conn.close()

    @staticmethod
    async def create_permission(dataset_id: int, entity_type: str, entity_id: str, permission_type: str, current_user: str) -> Dict:
        """
        Create a new dataset permission.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Validate dataset_id
            cursor.execute("SELECT 1 FROM datasets WHERE id = %s", (dataset_id,))
            if not cursor.fetchone():
                logger.warning(f"Dataset not found: id {dataset_id}")
                raise HTTPException(status_code=404, detail="Dataset not found")
            
            # Validate entity_id based on entity_type
            if entity_type == "user":
                cursor.execute("SELECT 1 FROM users WHERE username = %s", (entity_id,))
                if not cursor.fetchone():
                    logger.warning(f"User not found: {entity_id}")
                    raise HTTPException(status_code=404, detail="User not found")
            elif entity_type == "group":
                cursor.execute("SELECT 1 FROM `groups` WHERE name = %s", (entity_id,))
                if not cursor.fetchone():
                    logger.warning(f"Group not found: id {entity_id}")
                    raise HTTPException(status_code=404, detail="Group not found")
            
            # Insert permission
            query = """
            INSERT INTO dataset_permissions (dataset_id, entity_type, entity_id, permission_type)
            VALUES (%s, %s, %s, %s)
            """
            cursor.execute(query, (dataset_id, entity_type.value, entity_id, permission_type.value))
            conn.commit()
            permission_id = cursor.lastrowid
            logger.info(f"Created permission id {permission_id} for dataset {dataset_id}, {entity_type} {entity_id}")
            return {
                "id": permission_id,
                "dataset_id": dataset_id,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "permission_type": permission_type
            }
        except MySQLError as e:
            if e.errno == 1062:  # Duplicate entry
                logger.warning(f"Permission already exists for dataset {dataset_id}, {entity_type} {entity_id}, {permission_type}")
                raise HTTPException(status_code=400, detail="Permission already exists")
            logger.error(f"Failed to create permission for dataset {dataset_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to create permission")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def delete_permission(permission_id: int, current_user: str) -> None:
        """
        Delete a dataset permission by id.
        """
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        conn = None
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Delete permission
            query = "DELETE FROM dataset_permissions WHERE id = %s"
            cursor.execute(query, (permission_id,))
            if cursor.rowcount == 0:
                logger.warning(f"Permission not found: id {permission_id}")
                raise HTTPException(status_code=404, detail="Permission not found")
            conn.commit()
            logger.info(f"Deleted permission id {permission_id}")
        except MySQLError as e:
            logger.error(f"Failed to delete permission id {permission_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to delete permission")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    @staticmethod
    async def get_dataset_permissions(dataset_id: int, current_user: str) -> List[Dict]:
        """
        Retrieve all permissions for a dataset.
        """
        conn = None
        is_superadmin =  RoleModel.check_superadmin(current_user)
        if not is_superadmin:
            logger.warning(f"Unauthorized role creation attempt by user {current_user}")
            raise HTTPException(status_code=403, detail="Superadmin access required")
        try:
            conn = get_mysql_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Validate dataset_id
            cursor.execute("SELECT 1 FROM datasets WHERE id = %s", (dataset_id,))
            if not cursor.fetchone():
                logger.warning(f"Dataset not found: id {dataset_id}")
                raise HTTPException(status_code=404, detail="Dataset not found")
            
            # Get permissions
            query = """
            SELECT id, dataset_id, entity_type, entity_id, permission_type
            FROM dataset_permissions
            WHERE dataset_id = %s
            """
            cursor.execute(query, (dataset_id,))
            permissions = cursor.fetchall()
            return permissions
        except MySQLError as e:
            logger.error(f"Failed to fetch permissions for dataset {dataset_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to fetch permissions")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()
