"""Failure-Prevention Rulebook CRUD routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import db
from app.models import CreateRuleRequest, ToggleRuleRequest
from app.security import (
    SessionRecord,
    is_studio_admin,
    normalize_user_email,
    rate_limiter,
    require_authenticated_session,
    require_project_access,
    validate_uuid,
)

router = APIRouter(prefix="/api/rules", tags=["rules"])


def _annotate_rule(rule: dict, session: SessionRecord) -> dict:
    out = dict(rule)
    owner = normalize_user_email(out.pop("owner_email", ""))
    user_email = normalize_user_email(session.user_email)
    if out.get("scope") == "project" and out.get("project_id"):
        proj = db.get_project(str(out["project_id"]))
        can_edit = bool(proj and normalize_user_email(proj.get("owner_email")) == user_email)
    elif owner:
        can_edit = owner == user_email
    else:
        can_edit = is_studio_admin(session)
    out["can_edit"] = can_edit
    out["is_system_default"] = (out.get("scope") == "global" and not owner)
    return out


def _require_rule_write(rule_id: str, session: SessionRecord) -> dict:
    validate_uuid(rule_id, "rule_id")
    rule = db.get_rule(rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    if rule.get("scope") == "project" and rule.get("project_id"):
        require_project_access(str(rule["project_id"]), session, write=True)
        return rule
    owner = normalize_user_email(rule.get("owner_email"))
    if owner:
        if owner != normalize_user_email(session.user_email):
            raise HTTPException(status_code=404, detail="Rule not found.")
        return rule
    if not is_studio_admin(session):
        raise HTTPException(
            status_code=403,
            detail="Built-in studio default rules are read-only for non-admin accounts.",
        )
    return rule


@router.get("")
async def list_rules(
    request: Request,
    project_id: Optional[str] = None,
    session: SessionRecord = Depends(require_authenticated_session),
):
    if project_id:
        require_project_access(project_id, session, write=False)
    rate_limiter.check(request.client.host if request.client else "local", "read", 120)
    raw_rules = db.list_rules(project_id=project_id, owner_email=session.user_email)
    return {"rules": [_annotate_rule(r, session) for r in raw_rules]}


@router.post("")
async def create_rule(
    body: CreateRuleRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    if body.scope == "project":
        if not body.project_id:
            raise HTTPException(status_code=400, detail="project_id is required for project-scoped rules.")
        require_project_access(body.project_id, session, write=True)
    elif body.project_id:
        validate_uuid(body.project_id, "project_id")
    rule = db.create_rule(
        category=body.category,
        symptom=body.symptom.strip(),
        rule_instruction=body.rule_instruction.strip(),
        scope=body.scope,
        project_id=body.project_id,
        owner_email=session.user_email,
    )
    return {"rule": _annotate_rule(rule, session)}


@router.post("/{rule_id}/toggle")
async def toggle_rule(
    rule_id: str,
    body: ToggleRuleRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    _require_rule_write(rule_id, session)
    updated = db.toggle_rule(rule_id, body.enabled)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule not found.")
    return {"rule": _annotate_rule(updated, session)}


@router.post("/{rule_id}/delete")
async def delete_rule(
    rule_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    _require_rule_write(rule_id, session)
    if not db.delete_rule(rule_id):
        raise HTTPException(status_code=404, detail="Rule not found.")
    return {"deleted": True}
