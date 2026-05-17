import io
from datetime import date
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import engine, get_db
from models import Base, Resident, FollowUp, FollowUpField, Gift, Staff
from schemas import (
    RegisterRequest, RegisterResponse, QrcodeResponse,
    LoginRequest, ProfileUpdateRequest,
    StaffLoginRequest, FollowUpCreateRequest,
    FieldCreateRequest, FieldUpdateRequest,
    GiftCreateRequest, GiftUpdateRequest,
    StaffCreateRequest, StaffUpdateRequest, StaffPasswordRequest,
)
from services.wechat import generate_qrcode, code2session
import bcrypt
from services.auth import create_token, verify_token, require_admin, get_current_staff

import openpyxl

app = FastAPI(title="社区慢病居民健康随访系统")

app.mount("/static", StaticFiles(directory="static"), name="static")


# ---------- helper ----------

def _enrich_followup_data(data: dict, field_map: dict) -> list:
    """将 {field_key:{value,unit}} 转为 [{field_name,value,unit}]，按 sort_order 排序"""
    if not data:
        return []
    result = []
    for key, item in data.items():
        f = field_map.get(key)
        result.append({
            "field_key": key,
            "field_name": f.field_name if f else key,
            "value": item.get("value") if isinstance(item, dict) else item,
            "unit": item.get("unit", "") if isinstance(item, dict) else (f.unit if f else ""),
        })
    # 按字段 sort_order 排序
    def _sort_key(x):
        ff = field_map.get(x["field_key"])
        return ff.sort_order if ff else 999
    result.sort(key=_sort_key)
    return result



@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.get("/admin.html", include_in_schema=False)
def admin_page():
    return FileResponse("static/admin.html")


# ==================== 居民端 ====================

@app.post("/api/residents/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(Resident).filter(Resident.id_card == req.id_card).first()
    if existing:
        return RegisterResponse(code=1, message=f"该身份证已建档，档案编号为{existing.archive_no}")

    today = date.today()
    prefix = f"ARCH{today.strftime('%Y%m%d')}"
    max_archive = (
        db.query(Resident.archive_no)
        .filter(Resident.archive_no.like(f"{prefix}%"))
        .order_by(Resident.archive_no.desc()).first()
    )
    seq = int(max_archive[0][-3:]) + 1 if max_archive else 1
    archive_no = f"{prefix}{seq:03d}"

    try:
        openid = code2session(req.code)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    resident = Resident(
        archive_no=archive_no, name=req.name, id_card=req.id_card, phone=req.phone,
        height=req.height, weight=req.weight,
        hypertension=1 if req.hypertension else 0,
        diabetes=1 if req.diabetes else 0,
        coronary_heart_disease=1 if req.coronary_heart_disease else 0,
        stroke=1 if req.stroke else 0,
        copd=1 if req.copd else 0,
        chronic_kidney_disease=1 if req.chronic_kidney_disease else 0,
        openid_miniapp=openid,
    )
    db.add(resident); db.commit(); db.refresh(resident)
    return RegisterResponse(code=0, message="建档成功", data={
        "archive_no": archive_no,
        "qr_code_url": f"/api/residents/{archive_no}/qrcode",
    })


@app.post("/api/residents/login", response_model=QrcodeResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    try:
        openid = code2session(req.code)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    resident = db.query(Resident).filter(Resident.openid_miniapp == openid).first()
    if not resident:
        return QrcodeResponse(code=0, data={"has_profile": False})

    current_year = date.today().year
    follow_up_count = db.query(func.count(FollowUp.id)).filter(
        FollowUp.resident_id == resident.id, FollowUp.year == current_year
    ).scalar()

    return QrcodeResponse(code=0, data={
        "has_profile": True,
        "archive_no": resident.archive_no,
        "name": resident.name,
        "follow_up_count": follow_up_count or 0,
    })


@app.get("/api/residents/{archive_no}/records", response_model=QrcodeResponse)
def get_records(archive_no: str, db: Session = Depends(get_db)):
    resident = db.query(Resident).filter(Resident.archive_no == archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")

    fields = db.query(FollowUpField).filter(FollowUpField.is_active == 1).all()
    field_map = {f.field_key: f for f in fields}

    rows = (
        db.query(FollowUp, Gift.name.label("gift_name"))
        .outerjoin(Gift, FollowUp.gift_id == Gift.id)
        .filter(FollowUp.resident_id == resident.id)
        .order_by(FollowUp.follow_up_date.desc()).all()
    )

    records = [{
        "id": fu.id, "date": str(fu.follow_up_date),
        "quarter": fu.quarter, "year": fu.year,
        "data": _enrich_followup_data(fu.data, field_map),
        "gift_name": gift_name, "gift_issued": bool(fu.gift_issued),
    } for fu, gift_name in rows]

    return QrcodeResponse(code=0, data={"records": records})


@app.get("/api/residents/{archive_no}/profile", response_model=QrcodeResponse)
def get_profile(archive_no: str, db: Session = Depends(get_db)):
    resident = db.query(Resident).filter(Resident.archive_no == archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")

    current_year = date.today().year
    follow_up_count = db.query(func.count(FollowUp.id)).filter(
        FollowUp.resident_id == resident.id, FollowUp.year == current_year
    ).scalar()

    last_fu = db.query(FollowUp).filter(
        FollowUp.resident_id == resident.id
    ).order_by(FollowUp.follow_up_date.desc()).first()

    return QrcodeResponse(code=0, data={
        "archive_no": resident.archive_no, "name": resident.name,
        "id_card": resident.id_card, "phone": resident.phone,
        "height": resident.height, "weight": resident.weight,
        "hypertension": bool(resident.hypertension),
        "diabetes": bool(resident.diabetes),
        "coronary_heart_disease": bool(resident.coronary_heart_disease),
        "stroke": bool(resident.stroke),
        "copd": bool(resident.copd),
        "chronic_kidney_disease": bool(resident.chronic_kidney_disease),
        "follow_up_count": follow_up_count or 0,
        "last_follow_up_date": str(last_fu.follow_up_date) if last_fu else None,
        "created_at": str(resident.created_at),
    })


@app.put("/api/residents/{archive_no}/profile", response_model=QrcodeResponse)
def update_profile(archive_no: str, req: ProfileUpdateRequest, db: Session = Depends(get_db)):
    resident = db.query(Resident).filter(Resident.archive_no == archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")
    if req.height is not None: resident.height = req.height
    if req.weight is not None: resident.weight = req.weight
    if req.hypertension is not None: resident.hypertension = 1 if req.hypertension else 0
    if req.diabetes is not None: resident.diabetes = 1 if req.diabetes else 0
    if req.coronary_heart_disease is not None: resident.coronary_heart_disease = 1 if req.coronary_heart_disease else 0
    if req.stroke is not None: resident.stroke = 1 if req.stroke else 0
    if req.copd is not None: resident.copd = 1 if req.copd else 0
    if req.chronic_kidney_disease is not None: resident.chronic_kidney_disease = 1 if req.chronic_kidney_disease else 0
    db.commit()
    return QrcodeResponse(code=0, data={"message": "更新成功"})


@app.get("/api/residents/{archive_no}/qrcode", response_model=QrcodeResponse)
def get_qrcode(archive_no: str, db: Session = Depends(get_db)):
    resident = db.query(Resident).filter(Resident.archive_no == archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")
    if resident.qrcode_url:
        return QrcodeResponse(code=0, data={"qrcode_url": resident.qrcode_url})
    try:
        url = generate_qrcode(scene=archive_no)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    resident.qrcode_url = url; db.commit()
    return QrcodeResponse(code=0, data={"qrcode_url": url})


# ==================== 管理端 ====================

@app.post("/api/staff/login", response_model=QrcodeResponse)
def staff_login(req: StaffLoginRequest, db: Session = Depends(get_db)):
    staff = db.query(Staff).filter(Staff.username == req.username).first()
    if not staff:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not staff.status:
        raise HTTPException(status_code=403, detail="账号已被禁用")
    if not bcrypt.checkpw(req.password.encode(), staff.password_hash.encode()):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_token(staff.id, staff.username, staff.role)
    return QrcodeResponse(code=0, data={"token": token, "role": staff.role, "username": staff.username, "staff_id": staff.id})


@app.get("/api/residents/search", response_model=QrcodeResponse)
def search_residents(keyword: str = Query(default=""), db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    if not keyword: return QrcodeResponse(code=0, data=[])
    pattern = f"%{keyword}%"
    residents = db.query(Resident).filter(
        (Resident.name.like(pattern)) | (Resident.phone.like(pattern)) | (Resident.id_card.like(pattern))
    ).limit(50).all()
    current_year = date.today().year
    result = []
    for r in residents:
        count = db.query(func.count(FollowUp.id)).filter(FollowUp.resident_id == r.id, FollowUp.year == current_year).scalar()
        result.append({
            "archive_no": r.archive_no, "name": r.name, "phone": r.phone,
            "id_card": r.id_card[-6:] if r.id_card else "",
            "hypertension": bool(r.hypertension), "diabetes": bool(r.diabetes),
            "coronary_heart_disease": bool(r.coronary_heart_disease),
            "stroke": bool(r.stroke), "copd": bool(r.copd),
            "chronic_kidney_disease": bool(r.chronic_kidney_disease),
            "this_year_count": count or 0,
        })
    return QrcodeResponse(code=0, data=result)


@app.get("/api/residents/{archive_no}", response_model=QrcodeResponse)
def get_resident_detail(archive_no: str, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    resident = db.query(Resident).filter(Resident.archive_no == archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")

    fields = db.query(FollowUpField).filter(FollowUpField.is_active == 1).all()
    field_map = {f.field_key: f for f in fields}

    rows = (
        db.query(FollowUp, Gift.name.label("gift_name"))
        .outerjoin(Gift, FollowUp.gift_id == Gift.id)
        .filter(FollowUp.resident_id == resident.id)
        .order_by(FollowUp.follow_up_date.desc()).all()
    )

    return QrcodeResponse(code=0, data={
        "archive_no": resident.archive_no, "name": resident.name,
        "phone": resident.phone, "id_card": resident.id_card,
        "height": resident.height, "weight": resident.weight,
        "hypertension": bool(resident.hypertension),
        "diabetes": bool(resident.diabetes),
        "coronary_heart_disease": bool(resident.coronary_heart_disease),
        "stroke": bool(resident.stroke), "copd": bool(resident.copd),
        "chronic_kidney_disease": bool(resident.chronic_kidney_disease),
        "follow_ups": [{
            "id": fu.id, "date": str(fu.follow_up_date),
            "quarter": fu.quarter, "year": fu.year,
            "data": _enrich_followup_data(fu.data, field_map),
            "gift_name": gift_name, "gift_issued": bool(fu.gift_issued),
        } for fu, gift_name in rows],
    })


@app.post("/api/followups", response_model=QrcodeResponse)
def create_followup(req: FollowUpCreateRequest, db: Session = Depends(get_db), current_staff: dict = Depends(get_current_staff)):
    resident = db.query(Resident).filter(Resident.archive_no == req.archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")

    today = date.today()
    quarter = (today.month - 1) // 3 + 1
    year = today.year

    existing = db.query(FollowUp).filter(
        FollowUp.resident_id == resident.id,
        FollowUp.year == year, FollowUp.quarter == quarter,
    ).first()

    if existing and not req.overwrite:
        return QrcodeResponse(code=2, message="本季度已有随访记录，是否覆盖？", data={"existing_record_id": existing.id})

    # 获取字段配置，构建 data JSON
    fields = db.query(FollowUpField).filter(FollowUpField.is_active == 1).all()
    data = {}
    for f in fields:
        val = req.data.get(f.field_key) if req.data else None
        if val is not None:
            data[f.field_key] = {"value": val, "unit": f.unit}

    staff_id = current_staff.get("staff_id")

    if existing and req.overwrite:
        existing.data = data
        existing.gift_id = req.gift_id
        existing.gift_issued = 1 if req.gift_issued else 0
        existing.created_by = staff_id
        existing.follow_up_date = today
        db.commit()
        return QrcodeResponse(code=0, message="随访记录已覆盖更新")

    fu = FollowUp(
        resident_id=resident.id, follow_up_date=today,
        quarter=quarter, year=year, data=data,
        gift_id=req.gift_id, gift_issued=1 if req.gift_issued else 0,
        created_by=staff_id,
    )
    db.add(fu); db.commit()
    print(f"[模板消息] {resident.name}({resident.archive_no}) Q{quarter} 随访完成")
    return QrcodeResponse(code=0, message="随访录入成功")


@app.get("/api/followups/missed", response_model=QrcodeResponse)
def missed_followups(year: int = Query(...), quarter: int = Query(...), db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    residents = db.query(Resident).all()
    result = []
    for r in residents:
        completed = db.query(FollowUp.quarter).filter(FollowUp.resident_id == r.id, FollowUp.year == year).all()
        completed_qs = sorted(set(q for (q,) in completed))
        if quarter not in completed_qs:
            result.append({"archive_no": r.archive_no, "name": r.name, "phone": r.phone, "completed_quarters": completed_qs})
    return QrcodeResponse(code=0, data=result)


@app.get("/api/followups/missed/export")
def missed_export(year: int = Query(...), quarter: int = Query(...), db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    residents = db.query(Resident).all()
    rows = []
    for r in residents:
        completed = db.query(FollowUp.quarter).filter(FollowUp.resident_id == r.id, FollowUp.year == year).all()
        completed_qs = sorted(set(q for (q,) in completed))
        if quarter not in completed_qs:
            rows.append({"archive_no": r.archive_no, "name": r.name, "phone": r.phone or "",
                         "completed": ", ".join(f"Q{q}" for q in completed_qs) or "无", "missed": f"Q{quarter}"})
    wb = openpyxl.Workbook(); ws = wb.active
    ws.title = f"{year}Q{quarter}未随访"
    ws.append(["档案编号","姓名","手机号","已随访季度","未随访季度"])
    for row in rows:
        ws.append([row["archive_no"], row["name"], row["phone"], row["completed"], row["missed"]])
    output = io.BytesIO(); wb.save(output); output.seek(0)
    return StreamingResponse(output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=missed_{year}_Q{quarter}.xlsx"})


# --- 字段配置 CRUD ---

@app.get("/api/fields", response_model=QrcodeResponse)
def list_fields(db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    fields = db.query(FollowUpField).order_by(FollowUpField.sort_order).all()
    return QrcodeResponse(code=0, data=[{
        "id": f.id, "field_key": f.field_key, "field_name": f.field_name,
        "field_type": f.field_type, "unit": f.unit, "options": f.options,
        "is_required": bool(f.is_required), "sort_order": f.sort_order,
        "is_active": bool(f.is_active), "created_at": str(f.created_at),
    } for f in fields])


@app.get("/api/fields/active", response_model=QrcodeResponse)
def list_active_fields(db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    fields = db.query(FollowUpField).filter(FollowUpField.is_active == 1).order_by(FollowUpField.sort_order).all()
    return QrcodeResponse(code=0, data=[{
        "id": f.id, "field_key": f.field_key, "field_name": f.field_name,
        "field_type": f.field_type, "unit": f.unit, "options": f.options,
        "is_required": bool(f.is_required), "sort_order": f.sort_order,
    } for f in fields])


@app.post("/api/fields", response_model=QrcodeResponse)
def create_field(req: FieldCreateRequest, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    if db.query(FollowUpField).filter(FollowUpField.field_key == req.field_key).first():
        raise HTTPException(status_code=400, detail="字段标识已存在")
    f = FollowUpField(
        field_key=req.field_key, field_name=req.field_name, field_type=req.field_type,
        unit=req.unit, options=req.options, is_required=1 if req.is_required else 0,
        sort_order=req.sort_order,
    )
    db.add(f); db.commit(); db.refresh(f)
    return QrcodeResponse(code=0, data={"id": f.id, "field_key": f.field_key})


@app.put("/api/fields/{field_id}", response_model=QrcodeResponse)
def update_field(field_id: int, req: FieldUpdateRequest, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    f = db.query(FollowUpField).filter(FollowUpField.id == field_id).first()
    if not f:
        raise HTTPException(status_code=404, detail="字段不存在")
    if req.field_name is not None: f.field_name = req.field_name
    if req.field_type is not None: f.field_type = req.field_type
    if req.unit is not None: f.unit = req.unit
    if req.options is not None: f.options = req.options
    if req.is_required is not None: f.is_required = 1 if req.is_required else 0
    if req.sort_order is not None: f.sort_order = req.sort_order
    if req.is_active is not None: f.is_active = 1 if req.is_active else 0
    db.commit()
    return QrcodeResponse(code=0, data={"message": "更新成功"})


@app.delete("/api/fields/{field_id}", response_model=QrcodeResponse)
def delete_field(field_id: int, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    f = db.query(FollowUpField).filter(FollowUpField.id == field_id).first()
    if not f:
        raise HTTPException(status_code=404, detail="字段不存在")
    f.is_active = 0; db.commit()
    return QrcodeResponse(code=0, data={"message": "已停用"})


# --- 礼品 CRUD ---

@app.get("/api/gifts", response_model=QrcodeResponse)
def list_gifts(db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gifts = db.query(Gift).order_by(Gift.id.desc()).all()
    return QrcodeResponse(code=0, data=[{"id": g.id, "name": g.name, "status": g.status, "created_at": str(g.created_at)} for g in gifts])


@app.post("/api/gifts", response_model=QrcodeResponse)
def create_gift(req: GiftCreateRequest, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gift = Gift(name=req.name); db.add(gift); db.commit(); db.refresh(gift)
    return QrcodeResponse(code=0, data={"id": gift.id, "name": gift.name, "status": gift.status})


@app.put("/api/gifts/{gift_id}", response_model=QrcodeResponse)
def update_gift(gift_id: int, req: GiftUpdateRequest, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gift = db.query(Gift).filter(Gift.id == gift_id).first()
    if not gift: raise HTTPException(status_code=404, detail="礼品不存在")
    if req.name is not None: gift.name = req.name
    if req.status is not None: gift.status = req.status
    db.commit()
    return QrcodeResponse(code=0, data={"message": "更新成功"})


@app.delete("/api/gifts/{gift_id}", response_model=QrcodeResponse)
def delete_gift(gift_id: int, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gift = db.query(Gift).filter(Gift.id == gift_id).first()
    if not gift: raise HTTPException(status_code=404, detail="礼品不存在")
    gift.status = 0; db.commit()
    return QrcodeResponse(code=0, data={"message": "已停用"})


# --- 员工管理 ---

@app.get("/api/staff/me", response_model=QrcodeResponse)
def staff_me(current_staff: dict = Depends(get_current_staff)):
    return QrcodeResponse(code=0, data={
        "staff_id": current_staff.get("staff_id"),
        "username": current_staff.get("username"),
        "role": current_staff.get("role"),
    })


@app.get("/api/staff", response_model=QrcodeResponse)
def list_staff(db: Session = Depends(get_db), _admin: dict = Depends(require_admin)):
    staff_list = db.query(Staff).order_by(Staff.id).all()
    return QrcodeResponse(code=0, data=[{
        "id": s.id, "username": s.username, "role": s.role,
        "status": s.status, "created_at": str(s.created_at),
    } for s in staff_list])


@app.post("/api/staff", response_model=QrcodeResponse)
def create_staff(req: StaffCreateRequest, db: Session = Depends(get_db), _admin: dict = Depends(require_admin)):
    if db.query(Staff).filter(Staff.username == req.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    hashed = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    s = Staff(username=req.username, password_hash=hashed, role=req.role)
    db.add(s); db.commit(); db.refresh(s)
    return QrcodeResponse(code=0, data={"id": s.id, "username": s.username, "message": "创建成功"})


@app.put("/api/staff/{staff_id}", response_model=QrcodeResponse)
def update_staff(staff_id: int, req: StaffUpdateRequest, db: Session = Depends(get_db), _admin: dict = Depends(require_admin)):
    s = db.query(Staff).filter(Staff.id == staff_id).first()
    if not s: raise HTTPException(status_code=404, detail="员工不存在")
    if req.username is not None:
        if db.query(Staff).filter(Staff.username == req.username, Staff.id != staff_id).first():
            raise HTTPException(status_code=400, detail="用户名已存在")
        s.username = req.username
    if req.role is not None: s.role = req.role
    if req.status is not None: s.status = req.status
    db.commit()
    return QrcodeResponse(code=0, data={"message": "更新成功"})


@app.put("/api/staff/{staff_id}/password", response_model=QrcodeResponse)
def reset_staff_password(staff_id: int, req: StaffPasswordRequest, db: Session = Depends(get_db), _admin: dict = Depends(require_admin)):
    s = db.query(Staff).filter(Staff.id == staff_id).first()
    if not s: raise HTTPException(status_code=404, detail="员工不存在")
    s.password_hash = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt()).decode()
    db.commit()
    return QrcodeResponse(code=0, data={"message": "密码已重置"})


# --- 看板 ---

@app.get("/api/dashboard", response_model=QrcodeResponse)
def dashboard(year: int = Query(...), db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    total = db.query(func.count(Resident.id)).scalar()
    quarter_stats = {}
    for q in range(1, 5):
        completed = db.query(func.count(func.distinct(FollowUp.resident_id))).filter(
            FollowUp.year == year, FollowUp.quarter == q
        ).scalar()
        quarter_stats[f"Q{q}"] = {"completed": completed or 0, "total": total}
    gift_rows = db.query(Gift.name, func.count(FollowUp.id)).join(FollowUp, FollowUp.gift_id == Gift.id).filter(
        FollowUp.year == year
    ).group_by(Gift.name).all()
    gift_stats = [{"gift_name": name, "count": cnt} for name, cnt in gift_rows]
    return QrcodeResponse(code=0, data={"total_residents": total, "quarter_stats": quarter_stats, "gift_stats": gift_stats})
