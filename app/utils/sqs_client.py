import boto3
import json
import logging
from fastapi import HTTPException
from config import AWS_CONFIG

logger = logging.getLogger(__name__)
logging.getLogger('boto3').setLevel(logging.CRITICAL)
logging.getLogger('botocore').setLevel(logging.CRITICAL)
logging.getLogger('nose').setLevel(logging.CRITICAL)
logging.getLogger('s3transfer').setLevel(logging.CRITICAL)
logging.getLogger('urllib3').setLevel(logging.CRITICAL)

class SQSClient:
    def __init__(self, queue_url: str, region: str, aws_access_key_id: str, aws_secret_access_key: str):
        self.sqs = boto3.client(
            'sqs',
            region_name=region,
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key
        )
        self.queue_url = queue_url

    async def send_message(self, message: dict):
        """
        Send a message to the SQS queue.
        """
        try:
            response = self.sqs.send_message(
                QueueUrl=self.queue_url,
                MessageBody=json.dumps(message)
            )
            logger.info(f"Sent SQS message: {message}")
            return response
        except Exception as e:
            logger.error(f"Failed to send SQS message: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to send notification event")


# Initialize SQS client (replace with your queue URL)
sqs_client = SQSClient(
    queue_url=AWS_CONFIG['sqs_queue_url'],
    region=AWS_CONFIG['region_name'],
    aws_access_key_id=AWS_CONFIG['aws_access_key_id'],
    aws_secret_access_key=AWS_CONFIG['aws_secret_access_key']
)