-- 第六阶段：动态随访字段配置 数据库迁移脚本
-- 执行方式：mysql -u root -p healthy_demo < migrate.sql

USE healthy_demo;

-- 1. 删除旧随访记录表（测试数据不多，直接重建）
DROP TABLE IF EXISTS follow_ups;

-- 2. 重建随访记录表（移除 sbp/dbp/glucose，新增 data JSON）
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

-- 3. 新建随访字段配置表
CREATE TABLE followup_fields (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    field_key VARCHAR(32) NOT NULL COMMENT '字段标识 如 sbp/dbp/glucose',
    field_name VARCHAR(50) NOT NULL COMMENT '字段显示名 如 收缩压',
    field_type VARCHAR(16) NOT NULL DEFAULT 'number' COMMENT '字段类型：number/text/select',
    unit VARCHAR(16) NOT NULL DEFAULT '' COMMENT '单位',
    options JSON DEFAULT NULL COMMENT 'select类型的可选项',
    is_required TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否必填',
    sort_order INT NOT NULL DEFAULT 0 COMMENT '排序',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用 1启用0停用',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_field_key (field_key),
    INDEX idx_active_sort (is_active, sort_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='随访字段配置表';

-- 4. 插入默认的3个基础字段
INSERT INTO followup_fields (field_key, field_name, field_type, unit, is_required, sort_order) VALUES
('sbp', '收缩压', 'number', 'mmHg', 0, 1),
('dbp', '舒张压', 'number', 'mmHg', 0, 2),
('glucose', '血糖', 'number', 'mmol/L', 0, 3);

-- ============================================================
-- 第七阶段：员工账号管理升级
-- ============================================================

-- 5. staff 表新增 status 字段
ALTER TABLE staff ADD COLUMN status TINYINT(1) NOT NULL DEFAULT 1 COMMENT '1启用0禁用';
UPDATE staff SET status = 1;

-- 6. 将现有明文密码升级为 bcrypt
-- 需在 Python 环境执行：
-- python -c "import bcrypt,pymysql;c=pymysql.connect(host='localhost',user='root',password='123456',database='healthy_demo');cur=c.cursor();cur.execute('SELECT id,password_hash FROM staff');rows=cur.fetchall();[(cur.execute('UPDATE staff SET password_hash=%s WHERE id=%s',(bcrypt.hashpw(r[1].encode(),bcrypt.gensalt()).decode(),r[0]))) for r in rows];c.commit();c.close();print('done')"

-- ============================================================
-- 家庭账号与多成员管理
-- ============================================================

-- 7. residents 表新增家庭关系字段
ALTER TABLE residents ADD COLUMN primary_openid VARCHAR(64) DEFAULT NULL COMMENT '主账号openid';
ALTER TABLE residents ADD COLUMN relation VARCHAR(20) DEFAULT NULL COMMENT '与主账号关系：本人/配偶/父亲/母亲/儿子/女儿/其他';
-- 将现有数据的 primary_openid 填充为 openid_miniapp，relation 设为"本人"
UPDATE residents SET primary_openid = openid_miniapp, relation = '本人' WHERE primary_openid IS NULL;
-- 移除 openid_miniapp 唯一索引（允许同一微信建档多个家人），先加普通索引再删唯一索引
-- 注意：init.sql 中原为 INDEX idx_openid_miniapp，若之前建了唯一索引则执行下面两行
-- ALTER TABLE residents DROP INDEX idx_openid_miniapp;
-- ALTER TABLE residents ADD INDEX idx_openid_miniapp (openid_miniapp);