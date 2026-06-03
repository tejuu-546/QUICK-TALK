from backend import features
from backend import users
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from backend import auth
from backend import messages
from backend import websocket as ws
from backend import ai
from backend import reminders
from backend import ws_router
from backend import profile




app = FastAPI(
    title="Quick Talk",
    version="1.0.0",
    description="Real-time AI Chat Application"
)

# Static files
app.mount("/static", StaticFiles(directory="frontend"), name="static")

# Uploads folder
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/static/login.html")


# API Routes
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])

app.include_router(messages.router, prefix="/api/messages", tags=["Messages"])

app.include_router(ai.router, prefix="/api/ai", tags=["AI"])

app.include_router(users.router, prefix="/api", tags=["Users"])

app.include_router(ws_router.router, tags=["WebSocket"])
app.include_router(features.router)
app.include_router(
    profile.router,
    prefix="/api/profile",
    tags=["Profile"]
)

@app.on_event("startup")
async def startup_event():
    reminders.start_scheduler(app)
    print("✅ Quick Talk Server Started")

@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/static/login.html")

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )