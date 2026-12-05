from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models.user import User
from models.preferences import UserPreference


DEFAULT_PROFILE_NAME = "Nexa User"


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        return self.session.get(User, user_id)

    def get_by_email(self, email: str) -> Optional[User]:
        normalized = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized).limit(1)
        return self.session.execute(stmt).scalars().first()

    def get_first_user(self) -> Optional[User]:
        stmt = select(User).order_by(User.created_at.asc()).limit(1)
        return self.session.execute(stmt).scalars().first()

    def create_user(
        self,
        name: str,
        email: str,
        password_hash: str,
        city: Optional[str] = None,
    ) -> User:
        user = User(
            name=name.strip(),
            email=email.strip().lower(),
            password_hash=password_hash,
            city=city.strip() if city else None,
        )
        self.session.add(user)
        self.session.flush()
        return user

    def get_or_create_default_user(self, name: str | None = None, city: str | None = None) -> User:
        user = self.get_first_user()
        if user:
            return user
        user = User(name=(name or DEFAULT_PROFILE_NAME).strip() or DEFAULT_PROFILE_NAME, city=city)
        self.session.add(user)
        self.session.flush()
        return user

    def update_profile(self, user: User, name: str | None = None, city: str | None = None) -> User:
        if name is not None:
            user.name = name
        if city is not None:
            user.city = city
        self.session.add(user)
        self.session.flush()
        return user

    def list_preferences(self, user_id: uuid.UUID) -> list[UserPreference]:
        stmt = select(UserPreference).where(UserPreference.user_id == user_id).order_by(UserPreference.preference_key.asc())
        return list(self.session.execute(stmt).scalars().all())

    def get_preferences_dict(self, user_id: uuid.UUID) -> dict[str, str]:
        prefs = self.list_preferences(user_id)
        return {p.preference_key: p.preference_value for p in prefs}

    def upsert_preferences(self, user_id: uuid.UUID, preferences: dict[str, str]) -> dict[str, str]:
        existing = {p.preference_key: p for p in self.list_preferences(user_id)}
        for key, value in preferences.items():
            row = existing.get(key)
            if row:
                row.preference_value = value
                self.session.add(row)
            else:
                self.session.add(UserPreference(user_id=user_id, preference_key=key, preference_value=value))
        self.session.flush()
        return self.get_preferences_dict(user_id)
