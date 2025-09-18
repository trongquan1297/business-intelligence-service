import json
import boto3
import requests
import logging
import os
import jwt
from botocore.exceptions import ClientError
from datetime import datetime, timedelta

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# FastAPI endpoint
NOTIFY_URL = "https://biapi-dev.appotapay.com/api/notify"
BI_API_SECRET = os.environ.get("BI_API_SECRET")
JWT_ALGORITHM = "HS256"
JWT_EXP_MINUTES = 5

_cached_token = None
_cached_exp = None

def generate_cached_jwt():
    """
    Generate a short-lived JWT token and cache it.
    """
    global _cached_token, _cached_exp

    now = datetime.utcnow()
    if _cached_token and _cached_exp and now < _cached_exp:
        return _cached_token

    payload = {
        "sub": "lambda_notifier",
        "iat": now,
        "exp": now + timedelta(minutes=JWT_EXP_MINUTES)
    }
    token = jwt.encode(payload, BI_API_SECRET, algorithm=JWT_ALGORITHM)

    _cached_token = token
    _cached_exp = now + timedelta(minutes=JWT_EXP_MINUTES - 0.5)

    logger.info("Generated new JWT token")
    return _cached_token

def lambda_handler(event, context):
    try:
        for record in event['Records']:
            # Parse the SQS body
            try:
                body = json.loads(record['body'])
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON in record body: {record['body']}")
                continue  # Skip this record

            logger.info(f"Sending notification to API: {body}")

            token = generate_cached_jwt()
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}"
            }
            
            logger.info(f"access token: {headers}")
            # Send POST to FastAPI
            try:
                response = requests.post(
                    NOTIFY_URL,
                    json=body,
                    headers=headers,
                    timeout=5
                )
                response.raise_for_status()
            except requests.exceptions.RequestException as e:
                logger.error(f"Failed to send notification: {e}")
                continue  # Continue to next record

            logger.info(f"Notification sent for user: {body.get('username')}")

        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'All notifications processed'})
        }

    except Exception as e:
        logger.error("Unexpected error: ", exc_info=True)
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }
