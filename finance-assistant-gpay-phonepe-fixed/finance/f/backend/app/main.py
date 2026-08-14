from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.statements import router as statements_router

app = FastAPI(
    title="Finance Assistant - GPay & PhonePe Statement Converter",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(statements_router, prefix="/api/statements")


@app.get("/")
def root():
    return {
        "message": "Finance Assistant backend is running",
        "supported": ["Google Pay", "GPay", "PhonePe"],
    }


@app.get("/health")
def health():
    return {"status": "ok"}
