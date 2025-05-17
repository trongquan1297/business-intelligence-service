from fastapi import FastAPI
from app.routers import auth, database_metadata, chart, dataset, dashboard, comment, user, role, group
from app.dependencies import init_clients
from fastapi.middleware.cors import CORSMiddleware
from app.csrf_middleware import CSRFMiddleware

app = FastAPI(title="AI Chat API", description="API for AI-powered chat and analytics")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000","https://bi-dev.appotapay.com"],  # React/Next.js dev URL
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

# app.include_router(history.router, prefix="/history", tags=["History"])
# app.include_router(admin.router, prefix="/admin", tags=["Admin"])

@app.get("/")
async def root():
    return {"message": "Welcome to AI Chat API"}