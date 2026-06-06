from fastapi import APIRouter
from app.api import (
    auth, campaigns, leads, messages, dashboard, analytics, settings,
    recommendations, meetings, agents, conviction, deliverability, whatsapp,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(campaigns.router)
api_router.include_router(leads.router)
api_router.include_router(messages.router)
api_router.include_router(dashboard.router)
api_router.include_router(analytics.router)
api_router.include_router(settings.router)
api_router.include_router(recommendations.router)
api_router.include_router(meetings.router)
api_router.include_router(agents.router)
api_router.include_router(conviction.router)
api_router.include_router(deliverability.router)
api_router.include_router(whatsapp.router)
