# 社区慢病居民健康随访系统

面向社区慢病居民的年度四季度健康随访管理平台，涵盖居民微信小程序建档、工作人员Web后台录入随访数据、统计看板和礼品管理。

## 技术栈

| 层 | 技术 |
|------|------|
| 后端 API | Python 3.9+ / FastAPI / SQLAlchemy / Pydantic |
| 数据库 | MySQL 8.0 |
| 居民端 | 微信原生小程序 |
| 管理后台 | Vue 3 + Element Plus + ECharts（CDN 单文件） |

## 项目目录结构

```
HealthyDemo/
├── main.py                 # FastAPI 应用入口，所有 API 路由
├── database.py             # SQLAlchemy 引擎、Session、数据库连接配置
├── models.py               # ORM 模型：Resident / FollowUp / FollowUpField / Gift / Staff
├── schemas.py              # Pydantic 请求/响应模型
├── init.sql                # MySQL 建表脚本（5 张表 + 索引 + 外键）
├── migrate.sql             # 阶段升级迁移脚本
├── requirements.txt        # Python 依赖
├── .env.example            # 环境变量示例（本文档底部）
├── services/
│   ├── auth.py             # JWT 生成与验证（管理后台鉴权）
│   └── wechat.py           # 微信接口：code2session、二维码生成
├── static/
│   ├── admin.html          # Web 管理后台（单文件 SPA）
│   └── qrcodes/            # 居民个人二维码图片存储
└── miniapp/                # 微信小程序项目
    ├── app.js / .json / .wxss
    ├── utils/
    │   └── api.js           # 网络请求封装
    ├── images/              # TabBar 图标
    └── pages/
        ├── home/            # 首页（登录状态判断 + 随访进度）
        ├── profile/         # 个人中心（健康档案 + 随访记录）
        ├── register/        # 建档页
        ├── qrcode/          # 个人二维码展示
        ├── edit-profile/    # 完善健康信息
        └── followup/        # 工作人员扫码入口（占位）
```

## 环境要求

- Python 3.9+
- MySQL 8.0（或 MariaDB 10.3+）
- 微信开发者工具（小程序调试）
- 微信小程序 AppID + AppSecret（小程序端登录 + 公众号功能）

## 后端配置

### .env 文件

在项目根目录创建 `.env` 文件（或直接设置系统环境变量）：

```env
# 数据库
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=123456
DB_NAME=healthy_demo

# 微信
WX_APPID=wx_your_appid_here
WX_APPSECRET=your_appsecret_here

# JWT（生产环境请更换为随机字符串）
JWT_SECRET=healthy-demo-secret-key-change-in-production
```

所有变量均有默认值，不设置也可启动（微信接口除外）。

## 数据库初始化

### 全新安装

```bash
# 1. 创建数据库并建表（含默认随访字段配置）
mysql -u root -p < init.sql

# 2. 插入测试员工（管理后台登录用，密码为 123456 的 bcrypt 哈希）
python -c "import bcrypt; print(bcrypt.hashpw(b'123456', bcrypt.gensalt()).decode())"
# 将输出的哈希值替换下面的 HASH_VALUE
mysql -u root -p healthy_demo -e "INSERT INTO staff (username, password_hash, role, status) VALUES ('admin', 'HASH_VALUE', 'admin', 1);"
```

### 从旧版本升级

如果已经运行过旧版（follow_ups 表含 sbp/dbp/glucose 固定列），执行迁移脚本：

```bash
mysql -u root -p healthy_demo < migrate.sql
```

该脚本会 DROP 旧 follow_ups 表并重建（数据格式变为 JSON），同时新建 followup_fields 配置表并插入默认字段。

## 启动后端

```bash
# 安装依赖
pip install -r requirements.txt

# Windows CMD
set WX_APPID=wx你的AppID
set WX_APPSECRET=你的AppSecret
uvicorn main:app --port 8000 --reload

# macOS / Linux / Git Bash
export WX_APPID=wx你的AppID WX_APPSECRET=你的AppSecret
uvicorn main:app --port 8000 --reload
```

启动后访问 http://localhost:8000/docs 可查看 Swagger API 文档。

> 若数据库表已存在但缺少新字段（如后续升级），需手动执行 ALTER TABLE 添加列，或删除旧表重建。

## 小程序运行

1. 打开**微信开发者工具** → 导入项目 → 目录选择 `miniapp/`，填入 AppID（或选择测试号）
2. 右上角「详情」→「本地设置」→ 勾选 **「不校验合法域名」**
3. 确保后端已启动在 `localhost:8000`
4. 点击「编译」开始调试

小程序 tabBar 图标位于 `miniapp/images/`，可替换为正式图标（81×81px PNG）。

## 管理后台

启动后端后，浏览器打开：

```
http://localhost:8000/admin.html
```

默认测试账号：`admin` / `123456`

功能模块：

| 模块 | 功能 |
|------|------|
| 居民管理 | 按姓名/手机号/身份证搜索 → 查看健康档案 + 动态历史记录 → 录入随访（表单根据字段配置动态生成） |
| 未随访提醒 | 按年份+季度筛选未随访居民 → 导出 Excel |
| 礼品管理 | 增删改查，启用/停用切换 |
| 统计看板 | 四季度随访完成率卡片 + 礼品发放柱状图 |
| 随访字段配置 | 自定义随访录入字段：新增/修改/删除/排序，支持数字/文本/下拉三种类型 |
| 员工管理 | 管理员专属：新增/编辑/禁用员工账号，重置密码（bcrypt 加密） |

## 业务逻辑

### 居民建档流程

```
居民扫码 → 小程序建档页 → 填写信息 + wx.login 获取 code
→ POST /api/residents/register → 后端 code2session 换取 openid
→ 校验身份证唯一性 → 生成 ARCH+年月日+3位流水档案编号
→ 写库 → 返回档案编号 + 二维码路径
→ 小程序跳转首页 → 自动 re-login 更新登录状态
```

**档案编号规则：** `ARCH` + 年月日 + 3 位当日流水号，如 `ARCH20260518001`

### 居民身份识别流程

```
小程序启动 → app.js onLaunch → wx.login → POST /api/residents/login
→ 后端 code2session 换 openid → 查 residents.openid_miniapp
→ 找到：返回 name + archive_no + 本年度随访次数 → 首页显示"欢迎回来"
→ 未找到：返回 has_profile=false → 首页引导建档
```

每次打开小程序都会重新走一遍此流程，无 session 过期问题。

### 随访录入流程

```
工作人员登录管理后台 → 搜索居民（姓名/手机号/身份证/扫码枪扫描档案编号）
→ 点击居民展开随访录入 → 系统自动加载 /api/fields/active 动态渲染表单
→ 系统自动判断当前季度（1-3月→Q1，4-6月→Q2，7-9月→Q3，10-12月→Q4）
→ 检查本季度是否已有记录：
  - 无记录 → 直接提交 → 写库
  - 有记录 → 弹窗询问"是否覆盖" → 确认后更新已有记录
→ created_by 记录操作员工 ID（从 JWT token 解析）
```

### 未随访提醒逻辑

```
选择年份+季度 → GET /api/followups/missed
→ 遍历所有居民 → 查询每人该年度的已完成季度
→ 筛选当前季度未完成者 → 列表展示（含已完成季度标签）
→ 可导出 Excel（档案编号、姓名、手机号、已随访季度、未随访季度）
```

### 动态随访字段机制

`followup_fields` 表存储字段配置，`follow_ups.data` 列以 JSON 存储实际值：

**存储格式：** `{"sbp": {"value": 130, "unit": "mmHg"}, "spo2": {"value": 98, "unit": "%"}}`

**读取时增强：** 后端 `_enrich_followup_data()` 将 JSON 展开为数组，附带 `field_name` 和 `unit`，按 `sort_order` 排序。前端无需关心字段有哪些，直接遍历渲染。

### 员工权限模型

| 角色 | 权限 |
|------|------|
| admin（管理员） | 全部功能 + 员工管理（增删改查、重置密码、启用/禁用） |
| staff（普通员工） | 居民管理、随访录入、未随访提醒、礼品管理、统计看板（不含员工管理和字段配置） |

密码使用 bcrypt 哈希存储，登录时通过 `bcrypt.checkpw()` 校验。被禁用的员工（status=0）无法登录。

### 数据表关系

```
residents (居民) 1──N follow_ups (随访记录) N──1 gifts (礼品)
                              │
                              N──1 staff (操作员工)
                              │
                              └── follow_ups.data JSON 对应 followup_fields 配置
```

## 主要接口列表

### 居民端

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/residents/register` | 建档（验证身份证+手机号，生成档案编号） |
| POST | `/api/residents/login` | 微信登录（code → openid → 识别居民） |
| GET | `/api/residents/{archive_no}/profile` | 获取个人健康档案 |
| PUT | `/api/residents/{archive_no}/profile` | 完善健康信息 |
| GET | `/api/residents/{archive_no}/records` | 获取随访记录列表（data 为动态字段数组） |
| GET | `/api/residents/{archive_no}/qrcode` | 获取/生成个人二维码图片 URL |

### 管理端（需 Header: `Authorization: Bearer {token}`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/staff/login` | 员工登录，返回 JWT token |
| GET | `/api/residents/search?keyword=` | 模糊搜索居民 |
| GET | `/api/residents/{archive_no}` | 居民详情 + 历史随访（动态字段） |
| POST | `/api/followups` | 新增/覆盖随访（`data` 为 `{field_key: value}`） |
| GET | `/api/followups/missed?year=&quarter=` | 未随访居民列表 |
| GET | `/api/followups/missed/export?year=&quarter=` | 导出 Excel |
| GET | `/api/fields` | 随访字段配置列表（含停用） |
| POST | `/api/fields` | 新增字段 |
| PUT | `/api/fields/{id}` | 修改字段 |
| DELETE | `/api/fields/{id}` | 停用字段 |
| GET | `/api/fields/active` | 当前启用的字段（供表单动态渲染） |
| GET | `/api/staff/me` | 当前登录员工信息 |
| GET | `/api/staff` | 员工列表（仅 admin） |
| POST | `/api/staff` | 新增员工（仅 admin） |
| PUT | `/api/staff/{id}` | 编辑员工（仅 admin） |
| PUT | `/api/staff/{id}/password` | 重置密码（仅 admin） |
| GET | `/api/gifts` | 礼品列表 |
| POST | `/api/gifts` | 新增礼品 |
| PUT | `/api/gifts/{id}` | 修改礼品 |
| DELETE | `/api/gifts/{id}` | 停用礼品 |
| GET | `/api/dashboard?year=` | 统计看板数据 |

### 档案编号规则

格式：`ARCH` + 年月日 + 3 位当日流水号

示例：`ARCH20260518001`（2026 年 5 月 18 日第 1 位建档居民）

### 慢性病种类

高血压、糖尿病、冠心病、脑卒中、慢阻肺(COPD)、慢性肾病 — 建档时仅高血压和糖尿病为必填，其他四种可在小程序「我的」→「完善健康信息」中补充。

## 注意事项

- **微信 AppID/Secret**：小程序登录（wx.login → code2session）和公众号模板消息需要正确配置，否则建档接口 500
- **二维码**：居民个人二维码使用 Python `qrcode` 库本地生成，图片仅包含档案编号字符串，扫码枪可直接读取。图片缓存在 `static/qrcodes/`，同档案编号多次请求不会重复生成
- **JWT 密钥**：生产环境请修改 `.env` 中的 `JWT_SECRET` 为随机字符串
- **密码存储**：员工密码使用 bcrypt 哈希存储，登录通过 `bcrypt.checkpw()` 校验
- **小程序域名**：开发阶段需在微信开发者工具勾选「不校验合法域名」；上线前需在小程序后台配置 `request 合法域名` 为后端实际域名
- **扫码枪**：管理后台的随访录入支持扫码枪读取居民二维码中的档案编号，直接粘贴到搜索框即可定位居民
- **动态随访字段**：随访录入的字段（如血压、血糖、血氧饱和度等）可在管理后台「随访字段配置」中自行增删改，无需修改代码。字段类型支持数字（含单位）、文本、下拉选项。随访记录存储在 `follow_ups.data` JSON 列中，小程序端自动适配展示

pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
