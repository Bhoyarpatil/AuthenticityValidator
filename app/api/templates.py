"""Template Registry management endpoints (C6)."""
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.template_registry import template_registry

router = APIRouter(prefix="/v1/templates", tags=["Templates"])


class TemplateRegisterRequest(BaseModel):
    """Registration payload for a genuine template layout."""
    template_id: str = Field(..., description="Unique alphanumeric identifier")
    name: str = Field(..., description="Descriptive template name")
    category: str = Field("certificate", description="Document category")
    text_content: str = Field(..., description="Full text from genuine sample")
    page_count: int = Field(1, description="Page count of genuine template")


@router.get("", response_model=list[dict[str, Any]])
async def list_registered_templates() -> list[dict[str, Any]]:
    """List all registered genuine layout templates."""
    return template_registry.list_templates()


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_template_layout(request: TemplateRegisterRequest) -> dict[str, Any]:
    """Register a genuine document layout signature (stores layout, not file) (C6)."""
    return template_registry.register_template(
        template_id=request.template_id,
        name=request.name,
        category=request.category,
        text_content=request.text_content,
        page_count=request.page_count,
    )


@router.delete("/{template_id}")
async def delete_template(template_id: str) -> dict[str, Any]:
    """Delete a registered template."""
    deleted = template_registry.delete_template(template_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template '{template_id}' not found."
        )
    return {"status": "deleted", "template_id": template_id}
