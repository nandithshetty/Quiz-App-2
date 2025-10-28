from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.quiz_routes import router as quiz_router


app = FastAPI(title="YouTube Quiz Generator API", version="0.1.0")

# Allow local Streamlit by default
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"status": "ok", "message": "YouTube Quiz Generator API"}


app.include_router(quiz_router, prefix="/quiz", tags=["quiz"])
