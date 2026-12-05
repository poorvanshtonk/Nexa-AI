"""Catalog access for locally discovered Ollama models."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.ai_model import AIModel


class ModelRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_identity(
        self, provider: str, model_name: str, model_version: str
    ) -> Optional[AIModel]:
        stmt = select(AIModel).where(
            AIModel.provider == provider,
            AIModel.model_name == model_name,
            AIModel.model_version == model_version,
        )
        return self.session.execute(stmt).scalars().first()

    def get_by_id(self, model_id: uuid.UUID) -> Optional[AIModel]:
        return self.session.get(AIModel, model_id)

    def upsert(
        self,
        provider: str,
        model_name: str,
        model_version: str,
        configuration: dict[str, Any],
    ) -> AIModel:
        model = self.get_by_identity(provider, model_name, model_version)
        if model is None:
            model = AIModel(
                provider=provider,
                model_name=model_name,
                model_version=model_version,
                configuration=configuration,
            )
            self.session.add(model)
        else:
            model.configuration = configuration
            self.session.add(model)
        self.session.flush()
        return model

    def list_all(self) -> list[AIModel]:
        stmt = select(AIModel).order_by(AIModel.provider.asc(), AIModel.model_name.asc())
        return list(self.session.execute(stmt).scalars().all())
