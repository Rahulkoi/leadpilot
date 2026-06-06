from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.service import AuthService
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.schemas.auth import (
    RegisterRequest, LoginRequest, AuthResponse,
    TokenResponse, UserResponse, WorkspaceResponse, RefreshRequest,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    try:
        user, workspace, access, refresh = await service.register(
            email=req.email, password=req.password, full_name=req.full_name
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return AuthResponse(
        tokens=TokenResponse(access_token=access, refresh_token=refresh),
        user=UserResponse.model_validate(user),
        workspace=WorkspaceResponse.model_validate(workspace),
    )


@router.post("/login", response_model=AuthResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    try:
        user, workspace, access, refresh = await service.login(
            email=req.email, password=req.password
        )
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

    return AuthResponse(
        tokens=TokenResponse(access_token=access, refresh_token=refresh),
        user=UserResponse.model_validate(user),
        workspace=WorkspaceResponse.model_validate(workspace),
    )


@router.post("/token")
async def token(
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Form-based login for the Swagger 'Authorize' button (OAuth2 password flow).

    Swagger sends form fields username/password; we map username→email. Returns the
    standard {access_token, token_type} shape Swagger expects.
    """
    service = AuthService(db)
    try:
        user, workspace, access, refresh = await service.login(
            email=form.username, password=form.password
        )
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return {"access_token": access, "token_type": "bearer"}


@router.post("/refresh", response_model=dict)
async def refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    try:
        access = await service.refresh_token(req.refresh_token)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return {"access_token": access, "token_type": "bearer"}


@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return {
        "user": UserResponse.model_validate(user),
        "workspace": WorkspaceResponse.model_validate(workspace),
    }
