import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes.upload import router as upload_router
from api.routes.status import router as status_router
from api.routes.answersheet import router as answersheet_router
from utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Answer-to-Question AI System...")
    os.makedirs("output_files", exist_ok=True)
    os.makedirs("temp_files", exist_ok=True)
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="Answer to Question AI",
    description="Upload handwritten answer PDFs and get AI-generated question papers.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload_router, prefix="/api/v1", tags=["Upload"])
app.include_router(status_router, prefix="/api/v1", tags=["Status"])
app.include_router(answersheet_router, prefix="/api/v1", tags=["Answer Sheet"])

app.mount("/files", StaticFiles(directory="output_files"), name="files")


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "message": "Answer-to-Question API is running"}


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "version": "1.0.0"}
