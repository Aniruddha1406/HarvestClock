import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1 import router

app = FastAPI(
    title="HarvestClock",
    version="1.0.0",
    description="Asia/Kolkata calendar dates, whole kg and integer INR paise. Only health is implemented.",
    separate_input_output_schemas=False,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
