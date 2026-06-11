from fastapi import FastAPI

from app.routers import customers, leads, orders

app = FastAPI(
    title="Restaurant SMB Backend",
    description=(
        "Manage restaurant-sector customers, sales leads, and orders. New leads "
        "are scored and enriched asynchronously by a Groq-powered background worker."
    ),
    version="1.0.0",
)

app.include_router(customers.router, prefix="/api/v1")
app.include_router(leads.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
