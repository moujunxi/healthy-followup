import re
from typing import Optional, Union
from pydantic import BaseModel, field_validator


class RegisterRequest(BaseModel):
    name: str
    id_card: str
    phone: Optional[str] = None
    height: Optional[float] = None
    weight: Optional[float] = None
    hypertension: bool
    diabetes: bool
    coronary_heart_disease: bool = False
    stroke: bool = False
    copd: bool = False
    chronic_kidney_disease: bool = False
    notes: Optional[str] = None
    relation: str = "本人"
    code: str

    @field_validator("id_card")
    @classmethod
    def validate_id_card(cls, v: str) -> str:
        if not re.fullmatch(r"^\d{17}[\dXx]$", v):
            raise ValueError("身份证格式不正确")
        return v.upper()

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not re.fullmatch(r"^\d{11}$", v):
            raise ValueError("手机号必须为11位数字")
        return v

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("姓名不能为空")
        return v.strip()


class RegisterResponse(BaseModel):
    code: int
    message: str
    data: Optional[dict] = None


class QrcodeResponse(BaseModel):
    code: int
    data: Optional[Union[dict, list]] = None


class LoginRequest(BaseModel):
    code: str


class ProfileUpdateRequest(BaseModel):
    hypertension: Optional[bool] = None
    diabetes: Optional[bool] = None
    coronary_heart_disease: Optional[bool] = None
    stroke: Optional[bool] = None
    copd: Optional[bool] = None
    chronic_kidney_disease: Optional[bool] = None
    notes: Optional[str] = None


class StaffLoginRequest(BaseModel):
    username: str
    password: str


class FollowUpCreateRequest(BaseModel):
    archive_no: str
    data: dict = {}
    gift_id: Optional[int] = None
    gift_issued: bool = False
    overwrite: bool = False


class FieldCreateRequest(BaseModel):
    field_key: str
    field_name: str
    field_type: str = "number"
    unit: str = ""
    options: Optional[list] = None
    is_required: bool = False
    sort_order: int = 0


class FieldUpdateRequest(BaseModel):
    field_name: Optional[str] = None
    field_type: Optional[str] = None
    unit: Optional[str] = None
    options: Optional[list] = None
    is_required: Optional[bool] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class GiftCreateRequest(BaseModel):
    name: str


class GiftUpdateRequest(BaseModel):
    name: Optional[str] = None
    status: Optional[int] = None


class StaffCreateRequest(BaseModel):
    username: str
    password: str
    role: str = "staff"


class StaffUpdateRequest(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None
    status: Optional[int] = None


class StaffPasswordRequest(BaseModel):
    new_password: str
