from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models.message import Message


class MessageRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_for_conversation(self, conversation_id: uuid.UUID) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.message_order.asc(), Message.created_at.asc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def get_next_order(self, conversation_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(Message.message_order), 0)).where(
            Message.conversation_id == conversation_id
        )
        current_max = self.session.execute(stmt).scalar_one()
        return int(current_max) + 1

    def create(
        self,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        message_order: int | None = None,
    ) -> Message:
        order = message_order if message_order is not None else self.get_next_order(conversation_id)
        msg = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            message_order=order,
        )
        self.session.add(msg)
        self.session.flush()
        return msg

    def get_first_user_message(self, conversation_id: uuid.UUID) -> Optional[Message]:
        """First user turn, used to backfill placeholder conversation titles."""
        stmt = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == "user",
            )
            .order_by(Message.message_order.asc(), Message.created_at.asc())
            .limit(1)
        )
        return self.session.execute(stmt).scalars().first()

    def get_recent_history_items(
        self,
        conversation_id: uuid.UUID,
        limit: int = 20,
        exclude_message_ids: set[uuid.UUID] | None = None,
    ) -> list[dict[str, str]]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.message_order.desc(), Message.created_at.desc())
            .limit(limit)
        )
        rows = list(self.session.execute(stmt).scalars().all())
        rows.reverse()
        if exclude_message_ids:
            rows = [m for m in rows if m.message_id not in exclude_message_ids]
        return [m.to_history_item() for m in rows]
