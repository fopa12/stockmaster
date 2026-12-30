from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import auth, dashboard, datavision, demo, integrations, products, reference, sales, stock

app = FastAPI(
    title="StockMaster API",
    description="Gestion des stocks, ventes et fournisseurs — connectée à Kamershoes Canada",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # local + ALLOWED_ORIGINS (ex. l'interface de démo)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(reference.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(stock.router, prefix="/api")
app.include_router(sales.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(demo.router, prefix="/api")
app.include_router(integrations.router, prefix="/api")
app.include_router(datavision.router, prefix="/api")


@app.get("/", include_in_schema=False)
async def root():
    return {"application": "StockMaster API", "documentation": "/docs", "etat": "/api/health"}


@app.get("/api/health", tags=["Système"])
async def health():
    return {"status": "ok"}
