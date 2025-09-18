import boto3, logging
from config import AWS_CONFIG

logger = logging.getLogger(__name__)
logging.getLogger('boto3').setLevel(logging.CRITICAL)
logging.getLogger('botocore').setLevel(logging.CRITICAL)
logging.getLogger('nose').setLevel(logging.CRITICAL)
logging.getLogger('s3transfer').setLevel(logging.CRITICAL)
logging.getLogger('urllib3').setLevel(logging.CRITICAL)

dynamodb = boto3.resource(
    'dynamodb',
    region_name=AWS_CONFIG['region_name'],
    aws_access_key_id=AWS_CONFIG['aws_access_key_id'],
    aws_secret_access_key=AWS_CONFIG['aws_secret_access_key']
)
logger.debug(f"Connecting to DynamoDB with region: {AWS_CONFIG['region_name']}")
table = dynamodb.Table(AWS_CONFIG['dynamodb_table_name'])







