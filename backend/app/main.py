"""iOrta ERP server program.

Run it with:   uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs to try every endpoint in the browser.
"""
from fastapi import FastAPI

from .routers import auth, branches, orders, rooms, users

app = FastAPI(title="iOrta ERP", version="0.1.0")
app.include_router(auth.router)
app.include_router(branches.router)
app.include_router(users.router)
app.include_router(rooms.router)
app.include_router(orders.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
