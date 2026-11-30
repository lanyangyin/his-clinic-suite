"""门诊导诊/签到单：一张纸带条码，指引患者到药房、检验、检查、治疗、护士站等报到。"""
from datetime import date, datetime
from sqlalchemy import func
from sqlalchemy.orm import Session
from .models import CheckinEvent, CheckinSlip

DEPT_META = {
    "cashier": ("收费处", "门诊收费窗口", "S"),
    "pharmacy": ("门诊药房", "门诊药房取药窗口", "P"),
    "tcm_pharmacy": ("中药房", "中药房取药窗口", "T"),
    "lab": ("检验科", "检验科采血/标本接收窗口", "L"),
    "imaging": ("影像科", "影像科登记/检查室", "R"),
    "treatment": ("治疗室", "门诊治疗室", "Z"),
    "nurse": ("护士站", "门诊护士站/输液区", "N"),
    "surgery": ("手术室", "手术室等候区", "O"),
}
ACTIVE_DEPARTMENTS = tuple(DEPT_META)


def _ensure_slip(db: Session, encounter_id: int) -> CheckinSlip:
    slip = db.query(CheckinSlip).filter(CheckinSlip.encounter_id == encounter_id).first()
    if slip:
        return slip
    code = f"CK{encounter_id:08d}"
    slip = CheckinSlip(encounter_id=encounter_id, code=code)
    db.add(slip)
    db.commit()
    db.refresh(slip)
    return slip


def _destinations(db: Session, encounter_id: int) -> list[dict]:
    from app.modules.charges.models import EncounterCharge
    from app.modules.encounter.models import Prescription
    from app.modules.lis.models import LabRequest
    from app.modules.nursing.models import NursingOrder
    from app.modules.pacs.models import ImagingRequest
    from app.modules.surgery.models import SurgeryCase
    from app.modules.tcm.models import TcmPrescription
    from app.modules.treatment.models import TreatmentOrder
    from app.modules.treatment_room.models import TreatmentRoomCase

    found: dict[str, dict] = {}

    def add(code: str, item_name: str = "", note: str = "") -> None:
        label, location, _prefix = DEPT_META[code]
        row = found.setdefault(
            code,
            {"department": code, "label": label, "location": location, "items": [], "note": ""},
        )
        if item_name:
            row["items"].append(item_name)
        if note:
            row["note"] = note

    pending = (
        db.query(func.count(EncounterCharge.id))
        .filter(EncounterCharge.encounter_id == encounter_id, EncounterCharge.status == "pending")
        .scalar()
        or 0
    )
    if pending:
        add("cashier", f"{pending} 笔待缴费", "请先完成缴费，再按本单到对应科室报到")

    for row in db.query(Prescription).filter(Prescription.encounter_id == encounter_id).all():
        if row.status not in ("cancelled", "dc", "dispensed", "returned"):
            add("pharmacy", "西药/中成药处方", "请先缴费，再到药房取药窗口扫码报到")
    for row in db.query(TcmPrescription).filter(TcmPrescription.encounter_id == encounter_id).all():
        if getattr(row, "status", "") not in ("cancelled", "dc", "dispensed", "completed"):
            add("tcm_pharmacy", row.formula_name or "中药饮片处方", "请先缴费，再到中药房报到")
    for row in db.query(LabRequest).filter(LabRequest.encounter_id == encounter_id).all():
        if row.status not in ("cancelled", "dc", "reported", "reviewed"):
            add("lab", row.item_name, "请先缴费，再到检验科报到/采样")
    for row in db.query(ImagingRequest).filter(ImagingRequest.encounter_id == encounter_id).all():
        if row.status not in ("cancelled", "dc", "reported", "reviewed"):
            add("imaging", row.item_name, "请先缴费，再到影像科登记/检查室报到")
    for row in db.query(TreatmentOrder).filter(TreatmentOrder.encounter_id == encounter_id).all():
        if row.status in ("pending", "executing"):
            add("treatment", row.item_name, "请先缴费，再到治疗室报到")
    for row in db.query(NursingOrder).filter(NursingOrder.encounter_id == encounter_id).all():
        if row.status not in ("completed", "cancelled", "skipped"):
            add("nurse", row.item_name or "输液/护理执行", "请先缴费，再到护士站报到")
    for row in db.query(TreatmentRoomCase).filter(TreatmentRoomCase.encounter_id == encounter_id).all():
        if row.status in ("waiting", "in_progress"):
            add("treatment", row.procedure_name, "请先缴费，再到治疗室报到")
    for row in db.query(SurgeryCase).filter(SurgeryCase.encounter_id == encounter_id).all():
        if row.status in ("scheduled", "in_progress"):
            add("surgery", row.procedure_name, "请按预约时间到手术室等候区报到")

    return list(found.values())


def slip_data(db: Session, encounter_id: int) -> dict:
    from app.modules.encounter.service import get_encounter
    from app.modules.patient.service import get_patient
    from app.modules.registration.service import get_registration
    from app.modules.staff.service import get_doctor

    encounter = get_encounter(db, encounter_id)
    if not encounter:
        raise ValueError("就诊记录不存在")
    registration = get_registration(db, encounter.registration_id)
    patient = get_patient(db, registration.patient_id) if registration else None
    doctor = get_doctor(db, registration.doctor_id) if registration else None
    slip = _ensure_slip(db, encounter_id)
    events = {row.department: row for row in slip.events}
    destinations = []
    for row in _destinations(db, encounter_id):
        event = events.get(row["department"])
        row = dict(row)
        row["status"] = event.status if event else "pending"
        row["queue_no"] = event.queue_no if event else ""
        row["checked_at"] = event.checked_at if event else None
        row["checked_by"] = event.checked_by if event else ""
        destinations.append(row)
    return {
        "slip_id": slip.id,
        "code": slip.code,
        "encounter_id": encounter_id,
        "patient_id": patient.id if patient else 0,
        "patient_no": patient.patient_no if patient else "",
        "patient_name": patient.name if patient else "",
        "gender": patient.gender if patient else "",
        "age": patient.age if patient else None,
        "phone": patient.phone if patient else "",
        "doctor_name": doctor.name if doctor else "",
        "diagnosis": encounter.diagnosis or "",
        "created_at": encounter.created_at,
        "destinations": destinations,
        "pending_count": sum(1 for row in destinations if row["status"] == "pending"),
    }


def _next_queue_no(db: Session, department: str) -> str:
    prefix = DEPT_META.get(department, ("", "", "Q"))[2]
    today = datetime.now().date()
    count = (
        db.query(CheckinEvent)
        .filter(
            CheckinEvent.department == department,
            func.date(CheckinEvent.checked_at) == today.isoformat(),
        )
        .count()
    )
    return f"{prefix}{count + 1:03d}"


def scan(db: Session, code: str, department: str, operator: str = "") -> dict:
    code = (code or "").strip().upper()
    slip = db.query(CheckinSlip).filter(CheckinSlip.code == code).first()
    if not slip:
        raise ValueError("签到单不存在")
    destinations = {row["department"]: row for row in _destinations(db, slip.encounter_id)}
    if department not in destinations:
        label = DEPT_META.get(department, (department,))[0]
        raise ValueError(f"本单没有{label}待办项目")
    existing = (
        db.query(CheckinEvent)
        .filter(CheckinEvent.slip_id == slip.id, CheckinEvent.department == department)
        .first()
    )
    if existing:
        return _event_data(existing)
    row = destinations[department]
    event = CheckinEvent(
        slip_id=slip.id,
        department=department,
        label=row["label"],
        status="checked_in",
        queue_no=_next_queue_no(db, department),
        checked_at=datetime.now(),
        checked_by=operator,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return _event_data(event)


def _event_data(row: CheckinEvent) -> dict:
    return {
        "slip_id": row.slip_id,
        "department": row.department,
        "label": row.label,
        "status": row.status,
        "queue_no": row.queue_no,
        "checked_at": row.checked_at,
        "checked_by": row.checked_by,
    }


def list_by_code(db: Session, code: str) -> dict:
    code = (code or "").strip().upper()
    slip = db.query(CheckinSlip).filter(CheckinSlip.code == code).first()
    if not slip:
        raise ValueError("签到单不存在")
    return slip_data(db, slip.encounter_id)
