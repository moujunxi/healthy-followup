import io
from datetime import date
from urllib.parse import quote
from fastapi import FastAPI, Depends, HTTPException, Header, Query, UploadFile, File
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from database import engine, get_db
from models import Base, Resident, FollowUp, FollowUpField, Gift, Staff, OperationLog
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
from services.logger import log_action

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

    # 家庭关系：若为家人建档，primary_openid 设为当前微信 openid
    is_family = req.relation and req.relation != "本人"
    primary_openid = openid if is_family else openid
    relation = req.relation if req.relation else "本人"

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
        primary_openid=primary_openid,
        relation=relation,
        notes=req.notes,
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

    # 查该 openid 关联的所有成员（本人 + 家人）
    members = db.query(Resident).filter(
        (Resident.primary_openid == openid) | (Resident.openid_miniapp == openid)
    ).all()

    if not members:
        return QrcodeResponse(code=0, data={"has_profile": False})

    current_year = date.today().year
    member_list = []
    for r in members:
        count = db.query(func.count(FollowUp.id)).filter(
            FollowUp.resident_id == r.id, FollowUp.year == current_year
        ).scalar()
        member_list.append({
            "archive_no": r.archive_no,
            "name": r.name,
            "relation": r.relation or "本人",
            "is_current": r.primary_openid == openid,  # 用建档微信的视为当前
            "follow_up_count": count or 0,
        })

    # 默认选中第一个（自己）
    current = next((m for m in member_list if m["relation"] == "本人"), member_list[0])

    return QrcodeResponse(code=0, data={
        "has_profile": True,
        "members": member_list,
        "archive_no": current["archive_no"],
        "name": current["name"],
        "follow_up_count": current["follow_up_count"],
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
        "notes": resident.notes,
        "created_at": str(resident.created_at),
    })


@app.put("/api/residents/{archive_no}/profile", response_model=QrcodeResponse)
def update_profile(archive_no: str, req: ProfileUpdateRequest, db: Session = Depends(get_db)):
    resident = db.query(Resident).filter(Resident.archive_no == archive_no).first()
    if not resident:
        raise HTTPException(status_code=404, detail="档案编号不存在")
    if req.hypertension is not None: resident.hypertension = 1 if req.hypertension else 0
    if req.diabetes is not None: resident.diabetes = 1 if req.diabetes else 0
    if req.coronary_heart_disease is not None: resident.coronary_heart_disease = 1 if req.coronary_heart_disease else 0
    if req.stroke is not None: resident.stroke = 1 if req.stroke else 0
    if req.copd is not None: resident.copd = 1 if req.copd else 0
    if req.chronic_kidney_disease is not None: resident.chronic_kidney_disease = 1 if req.chronic_kidney_disease else 0
    if req.notes is not None: resident.notes = req.notes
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


# --- 批量导入 ---

@app.get("/api/residents/import/template")
def download_import_template(_staff: dict = Depends(get_current_staff)):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "居民档案导入模板"
    ws.append(["姓名", "身份证号", "手机号", "身高(cm)", "体重(kg)", "高血压(是/否)", "糖尿病(是/否)"])
    ws.append(["张三", "110101199001010000", "13800000000", 170, 70, "是", "否"])
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = "居民档案导入模板.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@app.post("/api/residents/import")
async def import_residents(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_staff: dict = Depends(get_current_staff),
):
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 格式文件")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件大小不能超过 10MB")

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content))
    except Exception:
        raise HTTPException(status_code=400, detail="无法解析 Excel 文件")

    ws = wb.active
    rows = list(ws.iter_rows(min_row=1, values_only=True))
    if len(rows) < 2:
        raise HTTPException(status_code=400, detail="文件中无数据行")

    today = date.today()
    prefix = f"ARCH{today.strftime('%Y%m%d')}"
    max_archive = (
        db.query(Resident.archive_no)
        .filter(Resident.archive_no.like(f"{prefix}%"))
        .order_by(Resident.archive_no.desc()).first()
    )
    seq = int(max_archive[0][-3:]) + 1 if max_archive else 1

    total = 0
    success = 0
    skip_exists = 0
    skip_error = 0
    errors = []
    exists = []
    new_residents = []

    for i, row in enumerate(rows):
        if i == 0:
            continue
        total += 1

        if not row or all(c is None or str(c).strip() == "" for c in row):
            total -= 1
            continue

        cols = [str(c).strip() if c is not None else "" for c in row]
        while len(cols) < 7:
            cols.append("")

        name = cols[0]
        id_card = cols[1]
        phone = cols[2]
        height_str = cols[3]
        weight_str = cols[4]
        hyper_str = cols[5]
        diabetes_str = cols[6]

        row_errors = []

        # 姓名校验
        if not name:
            row_errors.append(f"姓名为空")
        # 身份证校验
        id_upper = id_card.upper()
        if not id_upper:
            row_errors.append(f"身份证号为空")
        elif not (len(id_upper) == 18 and id_upper[:17].isdigit() and id_upper[17] in "0123456789X"):
            row_errors.append(f"身份证号格式不正确({id_card})")
        # 手机号校验
        if phone:
            if not (len(phone) == 11 and phone.isdigit()):
                row_errors.append(f"手机号格式不正确({phone})")
        # 身高校验
        height_val = None
        if height_str:
            try:
                height_val = float(height_str)
            except ValueError:
                row_errors.append(f"身高不是有效数字({height_str})")
        # 体重校验
        weight_val = None
        if weight_str:
            try:
                weight_val = float(weight_str)
            except ValueError:
                row_errors.append(f"体重不是有效数字({weight_str})")
        # 高血压校验
        hyper = hyper_str.strip()
        if hyper not in ("是", "否"):
            row_errors.append(f"高血压值必须为'是'或'否'({hyper_str})")
        # 糖尿病校验
        diabetes = diabetes_str.strip()
        if diabetes not in ("是", "否"):
            row_errors.append(f"糖尿病值必须为'是'或'否'({diabetes_str})")

        if row_errors:
            skip_error += 1
            errors.append({"row": i + 1, "name": name or "(空)", "reason": "; ".join(row_errors)})
            continue

        # 校验通过 ✅
        # 检查身份证是否存在
        existing = db.query(Resident).filter(Resident.id_card == id_upper).first()
        if existing:
            skip_exists += 1
            exists.append({"row": i + 1, "name": name, "archive_no": existing.archive_no})
            continue

        archive_no = f"{prefix}{seq:03d}"
        seq += 1

        resident = Resident(
            archive_no=archive_no,
            name=name,
            id_card=id_upper,
            phone=phone or None,
            height=height_val,
            weight=weight_val,
            hypertension=1 if hyper == "是" else 0,
            diabetes=1 if diabetes == "是" else 0,
            openid_miniapp="",
            primary_openid="",
            relation="本人",
        )
        new_residents.append(resident)
        success += 1

    if new_residents:
        db.add_all(new_residents)
    db.commit()

    log_action(
        current_staff.get("username", ""),
        "import_residents",
        f"成功{success}条/已存在{skip_exists}条/错误{skip_error}条",
    )

    return QrcodeResponse(code=0, data={
        "total": total,
        "success": success,
        "skip_exists": skip_exists,
        "skip_error": skip_error,
        "errors": errors,
        "exists": exists,
    })


# ==================== 管理端 ====================

@app.get("/api/logs", response_model=QrcodeResponse)
def get_logs(
    page: int = Query(1), page_size: int = Query(20),
    staff_name: str = Query(default=""), action: str = Query(default=""),
    start_date: str = Query(default=""), end_date: str = Query(default=""),
    db: Session = Depends(get_db),
    _staff: dict = Depends(get_current_staff),
):
    q = db.query(OperationLog)
    if staff_name: q = q.filter(OperationLog.staff_name.like(f"%{staff_name}%"))
    if action: q = q.filter(OperationLog.action == action)
    if start_date: q = q.filter(OperationLog.created_at >= start_date)
    if end_date: q = q.filter(OperationLog.created_at < end_date + " 23:59:59")
    total = q.count()
    logs = q.order_by(OperationLog.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return QrcodeResponse(code=0, data={
        "list": [{"id": l.id, "staff_name": l.staff_name, "action": l.action, "target": l.target,
                   "created_at": str(l.created_at)} for l in logs],
        "total": total,
    })


@app.post("/api/staff/login", response_model=QrcodeResponse)
def staff_login(req: StaffLoginRequest, db: Session = Depends(get_db)):
    staff = db.query(Staff).filter(Staff.username == req.username).first()
    if not staff:
        log_action(req.username, "login_failed", req.username)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not staff.status:
        log_action(staff.username, "login_failed", req.username)
        raise HTTPException(status_code=403, detail="账号已被禁用")
    if not bcrypt.checkpw(req.password.encode(), staff.password_hash.encode()):
        log_action(staff.username, "login_failed", req.username)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_token(staff.id, staff.username, staff.role)
    log_action(staff.username, "login_success", "")
    return QrcodeResponse(code=0, data={"token": token, "role": staff.role, "username": staff.username, "staff_id": staff.id})


@app.get("/api/residents/search", response_model=QrcodeResponse)
def search_residents(keyword: str = Query(default=""), db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    if not keyword: return QrcodeResponse(code=0, data=[])
    pattern = f"%{keyword}%"
    residents = db.query(Resident).filter(
        (Resident.archive_no.like(pattern)) | (Resident.name.like(pattern)) | (Resident.phone.like(pattern)) | (Resident.id_card.like(pattern))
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
        "notes": resident.notes,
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
        log_action(current_staff.get("username", ""), "followup_update", req.archive_no)
        return QrcodeResponse(code=0, message="随访记录已覆盖更新")

    fu = FollowUp(
        resident_id=resident.id, follow_up_date=today,
        quarter=quarter, year=year, data=data,
        gift_id=req.gift_id, gift_issued=1 if req.gift_issued else 0,
        created_by=staff_id,
    )
    db.add(fu); db.commit()
    log_action(current_staff.get("username", ""), "followup_create", req.archive_no)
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
    log_action(_staff.get("username", ""),"field_create", f.field_key)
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
    log_action(_staff.get("username", ""),"field_update", f.field_key)
    return QrcodeResponse(code=0, data={"message": "更新成功"})


@app.delete("/api/fields/{field_id}", response_model=QrcodeResponse)
def delete_field(field_id: int, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    f = db.query(FollowUpField).filter(FollowUpField.id == field_id).first()
    if not f:
        raise HTTPException(status_code=404, detail="字段不存在")
    f.is_active = 0; db.commit()
    log_action(_staff.get("username", ""),"field_delete", f.field_key)
    return QrcodeResponse(code=0, data={"message": "已停用"})


# --- 礼品 CRUD ---

@app.get("/api/gifts", response_model=QrcodeResponse)
def list_gifts(db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gifts = db.query(Gift).order_by(Gift.id.desc()).all()
    return QrcodeResponse(code=0, data=[{"id": g.id, "name": g.name, "status": g.status, "created_at": str(g.created_at)} for g in gifts])


@app.post("/api/gifts", response_model=QrcodeResponse)
def create_gift(req: GiftCreateRequest, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gift = Gift(name=req.name); db.add(gift); db.commit(); db.refresh(gift)
    log_action(_staff.get("username", ""),"gift_create", gift.name)
    return QrcodeResponse(code=0, data={"id": gift.id, "name": gift.name, "status": gift.status})


@app.put("/api/gifts/{gift_id}", response_model=QrcodeResponse)
def update_gift(gift_id: int, req: GiftUpdateRequest, db: Session = Depends(get_db), _staff: dict = Depends(get_current_staff)):
    gift = db.query(Gift).filter(Gift.id == gift_id).first()
    if not gift: raise HTTPException(status_code=404, detail="礼品不存在")
    if req.name is not None: gift.name = req.name
    if req.status is not None: gift.status = req.status
    db.commit()
    log_action(_staff.get("username", ""),"gift_update", gift.name)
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
    log_action(_admin.get("username", ""),"staff_create", s.username)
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
    log_action(_admin.get("username", ""),"staff_update", s.username)
    return QrcodeResponse(code=0, data={"message": "更新成功"})


@app.put("/api/staff/{staff_id}/password", response_model=QrcodeResponse)
def reset_staff_password(staff_id: int, req: StaffPasswordRequest, db: Session = Depends(get_db), _admin: dict = Depends(require_admin)):
    s = db.query(Staff).filter(Staff.id == staff_id).first()
    if not s: raise HTTPException(status_code=404, detail="员工不存在")
    s.password_hash = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt()).decode()
    db.commit()
    return QrcodeResponse(code=0, data={"message": "密码已重置"})


# --- 操作日志 ---

@app.get("/api/logs", response_model=QrcodeResponse)
def query_logs(
    page: int = Query(1), page_size: int = Query(20),
    staff_name: str = Query(default=""), action: str = Query(default=""),
    start_date: str = Query(default=""), end_date: str = Query(default=""),
    db: Session = Depends(get_db), _admin: dict = Depends(require_admin),
):
    conditions = []
    params = {}
    if staff_name:
        conditions.append("staff_name LIKE :sname")
        params["sname"] = f"%{staff_name}%"
    if action:
        conditions.append("action = :action")
        params["action"] = action
    if start_date:
        conditions.append("created_at >= :start")
        params["start"] = start_date
    if end_date:
        conditions.append("created_at <= :end")
        params["end"] = end_date + " 23:59:59"

    where = " AND ".join(conditions) if conditions else "1=1"
    total = db.execute(text(f"SELECT COUNT(*) FROM operation_logs WHERE {where}"), params).scalar()

    offset = (page - 1) * page_size
    rows = db.execute(
        text(f"SELECT * FROM operation_logs WHERE {where} ORDER BY created_at DESC LIMIT :limit OFFSET :offset"),
        {**params, "limit": page_size, "offset": offset},
    ).fetchall()

    return QrcodeResponse(code=0, data={
        "total": total,
        "page": page,
        "page_size": page_size,
        "list": [{
            "id": r[0], "staff_id": r[1], "staff_name": r[2],
            "action": r[3], "target": r[4], "detail": r[5],
            "ip": r[6], "created_at": str(r[7]),
        } for r in rows],
    })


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


# --- 数据导出 ---

@app.get("/api/export/residents")
def export_residents(db: Session = Depends(get_db), current_staff: dict = Depends(get_current_staff)):
    current_year = date.today().year
    residents = db.query(Resident).order_by(Resident.archive_no).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "居民档案"
    ws.append(["档案编号", "姓名", "身份证号", "手机号", "身高(cm)", "体重(kg)",
               "高血压", "糖尿病", "建档时间", "本年度已随访次数"])

    for r in residents:
        fu_count = db.query(func.count(FollowUp.id)).filter(
            FollowUp.resident_id == r.id, FollowUp.year == current_year
        ).scalar() or 0
        ws.append([
            r.archive_no, r.name, r.id_card, r.phone or "",
            r.height, r.weight,
            "是" if r.hypertension else "否",
            "是" if r.diabetes else "否",
            str(r.created_at)[:10] if r.created_at else "",
            fu_count,
        ])

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    log_action(current_staff.get("username", ""), "export_residents", f"共{len(residents)}条")

    filename = f"居民档案_{date.today().strftime('%Y%m%d')}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@app.get("/api/export/followups")
def export_followups(
    year: int = Query(default_factory=lambda: date.today().year),
    quarter: int = Query(default=0),
    db: Session = Depends(get_db),
    current_staff: dict = Depends(get_current_staff),
):
    fields = db.query(FollowUpField).filter(FollowUpField.is_active == 1).order_by(FollowUpField.sort_order).all()
    field_map = {f.field_key: f for f in fields}

    q = db.query(FollowUp, Resident, Gift, Staff).join(
        Resident, FollowUp.resident_id == Resident.id
    ).outerjoin(Gift, FollowUp.gift_id == Gift.id).outerjoin(
        Staff, FollowUp.created_by == Staff.id
    ).filter(FollowUp.year == year)

    if quarter > 0:
        q = q.filter(FollowUp.quarter == quarter)

    rows = q.order_by(FollowUp.follow_up_date.desc(), Resident.archive_no).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"{year}年随访明细"

    headers = ["档案编号", "姓名", "随访日期", "季度", "领取礼品", "录入人"]
    for f in fields:
        h = f.field_name
        if f.unit:
            h += f"({f.unit})"
        headers.append(h)
    ws.append(headers)

    for fu, resident, gift, staff in rows:
        row_data = [
            resident.archive_no,
            resident.name,
            str(fu.follow_up_date),
            f"Q{fu.quarter}",
            gift.name if gift else "",
            staff.username if staff else "",
        ]
        for f in fields:
            val = ""
            if fu.data and f.field_key in fu.data:
                item = fu.data[f.field_key]
                val = item.get("value") if isinstance(item, dict) else item
            row_data.append(val)
        ws.append(row_data)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    log_action(current_staff.get("username", ""), "export_followups",
               f"{year}年{'Q'+str(quarter) if quarter>0 else '全年'},{len(rows)}条")

    if quarter > 0:
        filename = f"随访明细_{year}_Q{quarter}.xlsx"
    else:
        filename = f"随访明细_{year}_全年.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
