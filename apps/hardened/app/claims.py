"""Claims: submit, list, view, approve and pay. HARDENED: fixes F05, F06, F08 and F09 (see Chapter 5)."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.auth import get_current_user
from app.db import get_db
from app.models import Claim, User
from app.validation import ClaimIdPath, SafeText

# Chapter 8: the status filter accepts only real statuses (an allow-list). Anything else
# gets the same 422. A first fix (free text, max 20 characters) made ZAP report a false
# Path Traversal: "claims" got 200, a long random value got 422 (evidence 08-04).
ClaimStatus = Literal["submitted", "approved", "rejected", "paid"]

router = APIRouter(prefix="/claims", tags=["claims"])


class ClaimRequest(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    description: SafeText = Field(min_length=1, max_length=500)  # Chapter 8: no NUL bytes


def to_dict(claim: Claim) -> dict:
    return {
        "id": claim.id,
        "owner_id": claim.owner_id,
        "amount": str(claim.amount),
        "description": claim.description,
        "status": claim.status,
        "approved_by": claim.approved_by,
        "paid_by": claim.paid_by,
    }


def can_view(user: User, claim: Claim, db: Session) -> bool:
    """F06 fix (A01:2025): who may see a claim is decided here, on the server."""
    if claim.owner_id == user.id or user.role == "finance":
        return True
    owner = db.get(User, claim.owner_id)
    return owner is not None and owner.manager_id == user.id  # the owner's own manager


@router.post("", status_code=201)
def submit_claim(
    request: ClaimRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    claim = Claim(owner_id=user.id, amount=request.amount, description=request.description)
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return to_dict(claim)


@router.get("")
def list_my_claims(
    status: ClaimStatus | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    # F05 fix (A05:2025): the query is built by SQLAlchemy and the status value is sent
    # to the database as a bound parameter. It is compared as data, never run as SQL.
    query = select(Claim).where(Claim.owner_id == user.id)
    if status:
        query = query.where(Claim.status == status)
    return [to_dict(claim) for claim in db.scalars(query.order_by(Claim.id))]


@router.get("/{claim_id}")
def view_claim(
    claim_id: ClaimIdPath,  # Chapter 8: within the database INTEGER range, else 422
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    claim = db.get(Claim, claim_id)
    # F06 fix: someone else's claim answers exactly like a claim that does not exist,
    # so the response does not even confirm which claim numbers are taken.
    if claim is None or not can_view(user, claim, db):
        raise HTTPException(status_code=404, detail="Claim not found")
    return to_dict(claim)


@router.post("/{claim_id}/approve")
def approve_claim(
    claim_id: ClaimIdPath,  # Chapter 8: within the database INTEGER range, else 422
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if user.role != "manager":
        raise HTTPException(status_code=403, detail="Only managers can approve claims")
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    # F08 fix (A06:2025): separation of duties is part of the design now. A manager may
    # approve only claims from people who report to them, which also rules out their own.
    owner = db.get(User, claim.owner_id)
    if owner is None or owner.manager_id != user.id:
        raise HTTPException(status_code=403, detail="You can only approve claims from your own team, never your own")
    if claim.status != "submitted":
        raise HTTPException(status_code=409, detail=f"Claim is already {claim.status}")
    claim.status = "approved"
    claim.approved_by = user.id
    audit.record(db, user.id, "claim.approved", claim.id, f"amount={claim.amount}")  # F09 fix
    db.commit()
    return to_dict(claim)


@router.post("/{claim_id}/pay")
def pay_claim(
    claim_id: ClaimIdPath,  # Chapter 8: within the database INTEGER range, else 422
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if user.role != "finance":
        raise HTTPException(status_code=403, detail="Only finance can pay claims")
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    if claim.owner_id == user.id:
        raise HTTPException(status_code=403, detail="You cannot pay your own claim")
    if claim.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved claims can be paid")
    claim.status = "paid"
    claim.paid_by = user.id
    audit.record(db, user.id, "claim.paid", claim.id, f"amount={claim.amount}")  # F09 fix
    db.commit()
    return to_dict(claim)
