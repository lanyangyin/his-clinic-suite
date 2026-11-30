from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.modules.auth.security import require_read_login, require_role
from .service import list_by_code, scan, slip_data

router = APIRouter(prefix="/checkin", tags=["checkin"], dependencies=[Depends(require_read_login)])


class ScanRequest(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    department: str = Field(min_length=1, max_length=30)


@router.post("/encounters/{encounter_id}/slip")
def create_slip(encounter_id: int, db: Session = Depends(get_db)):
    try:
        return slip_data(db, encounter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/encounters/{encounter_id}/slip")
def get_slip(encounter_id: int, db: Session = Depends(get_db)):
    try:
        return slip_data(db, encounter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/slips/{code}")
def get_by_code(code: str, db: Session = Depends(get_db)):
    try:
        return list_by_code(db, code)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/scan")
def scan_code(
    data: ScanRequest,
    db: Session = Depends(get_db),
    user=Depends(require_role("cashier", "nurse", "lab", "radiology", "pharmacist", "treatment", "admin")),
):
    try:
        return scan(db, data.code, data.department, user.username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
