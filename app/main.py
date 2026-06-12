from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import customers, leads, orders, outreach, events, stats

app = FastAPI(
    title="Restaurant SMB Backend",
    description=(
        "Manage restaurant-sector customers, sales leads, and orders. New leads "
        "flow through a multi-agent outreach pipeline (research → outreach writer → "
        "QA review) powered by Groq, running automatically on a schedule and on "
        "lead creation."
    ),
    version="2.0.0",
)

# Allow the Vite dev frontend (localhost:5173) to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(customers.router, prefix="/api/v1")
app.include_router(leads.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")
app.include_router(outreach.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
