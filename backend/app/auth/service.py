import uuid
from datetime import datetime, timedelta
import bcrypt
from jose import jwt, JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.auth.models import User, Workspace, WorkspaceMember, WorkspaceRole


def _password_bytes(plain: str) -> bytes:
    """Bcrypt uses at most 72 UTF-8 bytes of the password."""
    return plain.encode("utf-8")[:72]


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    def hash_password(self, password: str) -> str:
        return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("ascii")

    def verify_password(self, plain: str, hashed: str) -> bool:
        try:
            return bcrypt.checkpw(_password_bytes(plain), hashed.encode("ascii"))
        except ValueError:
            return False

    def create_access_token(self, user_id: str, workspace_id: str) -> str:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        payload = {
            "sub": str(user_id),
            "workspace_id": str(workspace_id),
            "exp": expire,
            "type": "access",
        }
        return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    def create_refresh_token(self, user_id: str, workspace_id: str) -> str:
        expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        payload = {
            "sub": str(user_id),
            "workspace_id": str(workspace_id),
            "exp": expire,
            "type": "refresh",
        }
        return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    async def register(self, email: str, password: str, full_name: str):
        # Check existing
        result = await self.db.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            raise ValueError("Email already registered")

        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=self.hash_password(password),
            full_name=full_name,
        )
        self.db.add(user)
        await self.db.flush()

        workspace = Workspace(
            id=uuid.uuid4(),
            name=f"{full_name}'s Workspace",
            owner_id=user.id,
        )
        self.db.add(workspace)
        await self.db.flush()

        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=WorkspaceRole.owner,
        )
        self.db.add(member)
        await self.db.flush()

        access = self.create_access_token(str(user.id), str(workspace.id))
        refresh = self.create_refresh_token(str(user.id), str(workspace.id))

        return user, workspace, access, refresh

    async def login(self, email: str, password: str):
        result = await self.db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user or not self.verify_password(password, user.password_hash):
            raise ValueError("Invalid email or password")

        # Get workspace
        result = await self.db.execute(
            select(Workspace).where(Workspace.owner_id == user.id)
        )
        workspace = result.scalar_one_or_none()
        if not workspace:
            # Get first workspace membership
            result = await self.db.execute(
                select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)
            )
            member = result.scalar_one_or_none()
            if member:
                result = await self.db.execute(
                    select(Workspace).where(Workspace.id == member.workspace_id)
                )
                workspace = result.scalar_one()

        access = self.create_access_token(str(user.id), str(workspace.id))
        refresh = self.create_refresh_token(str(user.id), str(workspace.id))

        return user, workspace, access, refresh

    async def refresh_token(self, refresh_token: str):
        try:
            payload = jwt.decode(refresh_token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
            if payload.get("type") != "refresh":
                raise ValueError("Invalid token type")
            user_id = payload.get("sub")
            workspace_id = payload.get("workspace_id")
        except JWTError:
            raise ValueError("Invalid refresh token")

        result = await self.db.execute(select(User).where(User.id == uuid.UUID(user_id)))
        user = result.scalar_one_or_none()
        if not user:
            raise ValueError("User not found")

        access = self.create_access_token(user_id, workspace_id)
        return access
