from fastapi import FastAPI, Depends, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from backend.database import init_db, engine
from backend.models import Base
from backend.schemas import AskRequest, AskResponse
from backend.rag import ask_rag
from backend.stt import speech_to_text
import os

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

@app.post("/api/stt")
async def speech_to_text_endpoint(file: UploadFile):
    """
    Endpoint để chuyển đổi giọng nói thành văn bản
    
    Args:
        file (UploadFile): File âm thanh
        
    Returns:
        dict: Văn bản đã chuyển đổi
    """
    # Tạo đường dẫn tạm thời
    upload_path = os.path.join("uploads", file.filename)
    
    # Lưu file tạm
    with open(upload_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)
    
    try:
        # Chuyển đổi thành văn bản
        text = speech_to_text(upload_path)
        
        return {"text": text}
    finally:
        # Xóa file tạm
        if os.path.exists(upload_path):
            os.remove(upload_path)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)