-- 社区慢病居民健康随访系统 - 建表脚本
-- Database: healthy_demo

CREATE DATABASE IF NOT EXISTS healthy_demo
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE healthy_demo;

SET NAMES utf8mb4;

-- 居民表
CREATE TABLE residents (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    archive_no VARCHAR(32) NOT NULL COMMENT '档案编号 ARCH+YYYYMMDD+3位流水',
    name VARCHAR(50) NOT NULL COMMENT '姓名',
    id_card VARCHAR(18) NOT NULL COMMENT '身份证号',
    phone VARCHAR(11) DEFAULT NULL COMMENT '手机号',
    height FLOAT DEFAULT NULL COMMENT '身高(cm)',
    weight FLOAT DEFAULT NULL COMMENT '体重(kg)',
    hypertension TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否高血压 1是0否',
    diabetes TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否糖尿病 1是0否',
    coronary_heart_disease TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否冠心病 1是0否',
    stroke TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否脑卒中 1是0否',
    copd TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否慢阻肺 1是0否',
    chronic_kidney_disease TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否慢性肾病 1是0否',
    openid_miniapp VARCHAR(64) NOT NULL COMMENT '微信小程序openid',
    primary_openid VARCHAR(64) DEFAULT NULL COMMENT '主账号openid',
    relation VARCHAR(20) DEFAULT NULL COMMENT '与主账号关系',
    openid_mp VARCHAR(64) DEFAULT NULL COMMENT '公众号openid',
    qrcode_url VARCHAR(512) DEFAULT NULL COMMENT '小程序码图片URL',
    notes VARCHAR(500) DEFAULT NULL COMMENT '其他病史备注',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '建档时间',
    UNIQUE KEY uk_archive_no (archive_no),
    UNIQUE KEY uk_id_card (id_card),
    INDEX idx_openid_miniapp (openid_miniapp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='居民表';

-- 礼品表
CREATE TABLE gifts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL COMMENT '礼品名称',
    status TINYINT(1) NOT NULL DEFAULT 1 COMMENT '状态 1启用0停用',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='礼品表';

-- 工作人员表
CREATE TABLE staff (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL COMMENT '用户名',
    password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希',
    role VARCHAR(20) NOT NULL DEFAULT 'staff' COMMENT '角色',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='工作人员表';

-- 随访记录表
CREATE TABLE follow_ups (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    resident_id BIGINT NOT NULL COMMENT '居民ID',
    follow_up_date DATE NOT NULL COMMENT '随访日期',
    quarter TINYINT NOT NULL COMMENT '季度 1-4',
    year SMALLINT NOT NULL COMMENT '年份',
    data JSON DEFAULT NULL COMMENT '随访数据 {field_key:{value,unit}}',
    gift_id BIGINT DEFAULT NULL COMMENT '发放礼品ID',
    gift_issued TINYINT(1) NOT NULL DEFAULT 0 COMMENT '礼品是否发放 1是0否',
    created_by BIGINT DEFAULT NULL COMMENT '录入人员ID',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    INDEX idx_resident_id (resident_id),
    INDEX idx_follow_up_date (follow_up_date),
    INDEX idx_year_quarter (year, quarter),
    INDEX idx_gift_id (gift_id),
    CONSTRAINT fk_follow_up_resident FOREIGN KEY (resident_id) REFERENCES residents(id),
    CONSTRAINT fk_follow_up_gift FOREIGN KEY (gift_id) REFERENCES gifts(id),
    CONSTRAINT fk_follow_up_staff FOREIGN KEY (created_by) REFERENCES staff(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='随访记录表';

-- 随访字段配置表
CREATE TABLE followup_fields (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    field_key VARCHAR(32) NOT NULL COMMENT '字段标识',
    field_name VARCHAR(100) NOT NULL COMMENT '字段显示名',
    field_type VARCHAR(16) NOT NULL DEFAULT 'number' COMMENT 'number/text/select',
    unit VARCHAR(16) NOT NULL DEFAULT '' COMMENT '单位',
    options JSON DEFAULT NULL COMMENT 'select类型的可选项',
    is_required TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否必填',
    sort_order INT NOT NULL DEFAULT 0 COMMENT '排序',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_field_key (field_key),
    INDEX idx_active_sort (is_active, sort_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='随访字段配置表';

-- 默认字段
INSERT INTO followup_fields (field_key, field_name, field_type, unit, is_required, sort_order) VALUES
('sbp', '收缩压', 'number', 'mmHg', 0, 1),
('dbp', '舒张压', 'number', 'mmHg', 0, 2),
('glucose', '血糖', 'number', 'mmol/L', 0, 3);

-- 操作日志表
CREATE TABLE operation_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    staff_name VARCHAR(50) NOT NULL COMMENT '操作员工名',
    action VARCHAR(32) NOT NULL COMMENT '操作类型',
    target VARCHAR(200) NOT NULL DEFAULT '' COMMENT '操作对象',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    INDEX idx_action (action),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='操作日志表';
