"""Persistence for registered tools and their invocation history."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.tool_integration import ToolIntegration
from models.tool_invocation import ToolInvocation


class ToolRepository:
    def __init__(self, session: Session):
        self.session = session

    def ensure_integration(
        self, tool_code: str, display_name: str, category: str
    ) -> Optional[ToolIntegration]:
        """Get or create the catalog row an invocation must reference."""
        stmt = select(ToolIntegration).where(ToolIntegration.tool_code == tool_code)
        integration = self.session.execute(stmt).scalars().first()
        if integration is None:
            integration = ToolIntegration(
                tool_code=tool_code,
                display_name=display_name,
                category=category,
                is_enabled=True,
            )
            self.session.add(integration)
            self.session.flush()
        return integration

    def log_invocation(
        self,
        message_id: uuid.UUID,
        tool_id: uuid.UUID,
        arguments: dict[str, Any],
        output: str,
        status: str = "succeeded",
    ) -> None:
        invocation = ToolInvocation(
            message_id=message_id,
            tool_id=tool_id,
            status=status if status in {"pending", "succeeded", "failed", "cancelled"} else "failed",
            input_payload=arguments or {},
            output_text=output[:10000] if output else None,
            completed_at=datetime.now(timezone.utc),
        )
        self.session.add(invocation)
        self.session.flush()
