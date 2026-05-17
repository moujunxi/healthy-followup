import os
from pathlib import Path
import qrcode
import requests
from dotenv import load_dotenv

load_dotenv()

WX_APPID = os.getenv("WX_APPID", "")
WX_APPSECRET = os.getenv("WX_APPSECRET", "")
QRCODE_DIR = Path("static/qrcodes")


def code2session(code: str) -> str:
    resp = requests.get(
        "https://api.weixin.qq.com/sns/jscode2session",
        params={
            "appid": WX_APPID,
            "secret": WX_APPSECRET,
            "js_code": code,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    data = resp.json()
    if "openid" not in data:
        raise Exception(f"code2session失败: {data.get('errmsg', '未知错误')}")
    return data["openid"]


def generate_qrcode(scene: str) -> str:
    QRCODE_DIR.mkdir(parents=True, exist_ok=True)

    filepath = QRCODE_DIR / f"{scene}.png"
    if filepath.exists():
        return f"/static/qrcodes/{scene}.png"

    img = qrcode.make(scene)
    img.save(filepath)
    return f"/static/qrcodes/{scene}.png"
