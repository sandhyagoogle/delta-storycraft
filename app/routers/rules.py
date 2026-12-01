"""Failure-Prevention Rulebook CRUD routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import db
from app.models import CreateRuleRequest, ToggleRuleRequest
from app.security import SessionRecord, rate_limiter, require_authenticated_session, validate_uuid

router = APIRouter(prefix="/api/rules", tags=["rules"])


@router.get("")
async def list_rules(
    request: Request,
    project_id: Optional[str] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    if project_id:
        validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "read", 120)
    return {"rules": db.list_rules(project_id=project_id)}


@router.post("")
async def create_rule(
    body: CreateRuleRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    if body.project_id:
        validate_uuid(body.project_id, "project_id")
    rule = db.create_rule(
        category=body.category,
        symptom=body.symptom.strip(),
        rule_instruction=body.rule_instruction.strip(),
        scope=body.scope,
        project_id=body.project_id,
    )
    return {"rule": rule}


@router.post("/{rule_id}/toggle")
async def toggle_rule(
    rule_id: str,
    body: ToggleRuleRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(rule_id, "rule_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    updated = db.toggle_rule(rule_id, body.enabled)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule not found.")
    return {"rule": updated}


@router.post("/{rule_id}/delete")
async def delete_rule(
    rule_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(rule_id, "rule_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    if not db.delete_rule(rule_id):
        raise HTTPException(status_code=404, detail="Rule not found.")
    return {"deleted": True}
