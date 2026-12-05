from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models.conversation import Conversation


class ConversationRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        user_id: uuid.UUID,
        title: str = "New conversation",
        model_id: uuid.UUID | None = None,
    ) -> Conversation:
        conversation = Conversation(
            user_id=user_id, title=title.strip() or "New conversation", model_id=model_id
        )
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def list_for_user(self, user_id: uuid.UUID, include_archived: bool = True) -> list[Conversation]:
        stmt = select(Conversation).where(Conversation.user_id == user_id)
        if not include_archived:
            stmt = stmt.where(Conversation.is_archived.is_(False))
        stmt = stmt.order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
        return list(self.session.execute(stmt).scalars().all())

    def get_by_id(self, conversation_id: uuid.UUID) -> Optional[Conversation]:
        return self.session.get(Conversation, conversation_id)

    def get_for_user(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Optional[Conversation]:
        stmt = select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == user_id,
        )
        return self.session.execute(stmt).scalars().first()

    def rename(self, conversation: Conversation, title: str) -> Conversation:
        conversation.title = title
        conversation.updated_at = datetime.now(timezone.utc)
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def set_archived(self, conversation: Conversation, archived: bool = True) -> Conversation:
        conversation.is_archived = archived
        conversation.updated_at = datetime.now(timezone.utc)
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def touch(self, conversation: Conversation) -> None:
        conversation.updated_at = datetime.now(timezone.utc)
        self.session.add(conversation)

    def set_model(self, conversation: Conversation, model_id: uuid.UUID | None) -> Conversation:
        conversation.model_id = model_id
        conversation.updated_at = datetime.now(timezone.utc)
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def delete(self, conversation: Conversation) -> None:
        # Cascades to messages via FK; no manual silent deletion beyond schema-defined cascade.
        self.session.delete(conversation)
        self.session.flush()
