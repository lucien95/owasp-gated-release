"""Bulk import of claims exported from the old expense system. HARDENED: fixes F10 (see Chapter 5).

F10 fix (A08:2025 Software or Data Integrity Failures): the import accepts plain JSON,
checked field by field. JSON can only describe data (text, numbers, lists); unlike
pickle, reading it can never run code. Anything that does not match the expected
shape is rejected before it touches the database.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import audit
from app.auth import get_current_user
from app.db import get_db
from app.models import Claim, User
from app.validation import DbId, SafeText

router = APIRouter(prefix="/claims", tags=["claims"])

MAX_ROWS = 500


class ImportedClaim(BaseModel):
    owner_id: DbId
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    description: SafeText = Field(min_length=1, max_length=500)  # Chapter 8: no NUL bytes


class ImportRequest(BaseModel):
    claims: list[ImportedClaim] = Field(min_length=1, max_length=MAX_ROWS)


@router.post("/import", status_code=201)
def import_claims(
    request: ImportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if user.role != "finance":
        raise HTTPException(status_code=403, detail="Only finance can import claims")
    for row in request.claims:
        if db.get(User, row.owner_id) is None:
            raise HTTPException(status_code=422, detail=f"Unknown owner_id {row.owner_id}")
        db.add(Claim(owner_id=row.owner_id, amount=row.amount, description=row.description))
    audit.record(db, user.id, "claims.imported", None, f"rows={len(request.claims)}")
    db.commit()
    return {"imported": len(request.claims)}
