from fastapi import FastAPI, WebSocket, Depends, WebSocketDisconnect, HTTPException, Request
from app.routers import auth, database_metadata, chart, dataset, dashboard, comment, user, role, group
from app.dependencies import init_clients, get_current_user
from app.model.websocket import table
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse
from botocore.exceptions import ClientError
from fastapi.responses import JSONResponse
from config import APP_ENV
import json
from app.csrf_middleware import CSRFMiddleware
from typing import Dict
import logging

logger = logging.getLogger(__name__)

app = FastAPI(title="AI Chat API", description="API for AI-powered chat and analytics")

class ForceHTTPSMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if APP_ENV == "local":
            return await call_next(request)
        proto = request.headers.get("x-forwarded-proto")
        if proto != "https":
            # Nếu không phải https, redirect thủ công
            return RedirectResponse("https://" + request.url.hostname + str(request.url.path))
        return await call_next(request)

app.add_middleware(ForceHTTPSMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000","https://bi-dev.appotapay.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(CSRFMiddleware)

@app.on_event("startup")
async def startup_event():
    init_clients()


app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(dataset.router, prefix="/api/datasets", tags=["datasets"])
app.include_router(chart.router, prefix="/api/charts", tags=["charts"])
app.include_router(database_metadata.router, prefix="/api/database", tags=["charts"])
app.include_router(dashboard.router, prefix="/api/dashboards", tags=["dashboards"])
app.include_router(comment.router, prefix="/api/comments", tags=["comments"])
app.include_router(user.router, prefix="/api/users", tags=["users"])
app.include_router(role.router, prefix="/api/roles", tags=["roles"])
app.include_router(group.router, prefix="/api/groups", tags=["groups"])

active_connections: Dict[str, WebSocket] = {}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, username: str = Depends(get_current_user)):
    connection_id = str(id(websocket))  # Unique ID for connection
    endpoint = "ws://localhost:8000/ws"  # Update for production
    await websocket.accept()
    try:
        table.put_item(
            Item={
                'username': username,
                'connection_id': connection_id,
                'endpoint': endpoint
            }
        )
        logger.info(f"Stored connection for {username}")
    except ClientError as e:
        logger.error(f"Failed to store connection for {username}: {str(e)}")
        await websocket.close(code=1011)
        return

    # Store in active_connections
    active_connections[f"{username}:{connection_id}"] = websocket
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {username}, connection_id: {connection_id}")
        # Clean up
        try:
            table.delete_item(Key={'username': username})
            active_connections.pop(f"{username}:{connection_id}", None)
        except ClientError as e:
            logger.error(f"Failed to delete connection for {username}: {str(e)}")

@app.post("/api/notify")
async def notify(notification: dict):
    """
    Push notification to connected clients.
    """
    try:
        username = notification.get('username')
        if not username:
            raise HTTPException(status_code=400, detail="Missing username in notification")
        
        # Find active connections for username
        for key, ws in list(active_connections.items()):
            if key.startswith(f"{username}:"):
                try:
                    await ws.send_text(json.dumps(notification))
                    logger.info(f"Sent notification to {username}")
                except Exception as e:
                    logger.error(f"Failed to send notification to {username}: {str(e)}")
                    active_connections.pop(key, None)
        return JSONResponse(content={"message": "Notification sent"})
    except Exception as e:
        logger.error(f"Error processing notification: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
async def root():
    return {"message": "Welcome to AI Chat API"}