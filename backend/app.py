from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from backend.database import init_db, engine
from backend.models import Base
from backend.schemas import AskRequest, AskResponse
from backend.rag import ask_rag

app = FastAPI(title="tra-cuu-dong-y")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()

@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.post("/api/ask", response_model=AskResponse)
async def ask_endpoint(request: AskRequest):
    """
    Endpoint để hỏi câu hỏi
    """
    return ask_rag(request.cau_hoi, request.che_do)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)