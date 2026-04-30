-- =========================================================
-- 中小型制造工厂物资采购与仓储管理系统 - 建表脚本
-- 适用数据库：MySQL 8.0
-- 使用方式：在 Navicat 中打开并执行本文件
-- =========================================================

-- 1. 创建数据库（如果已存在则不重复创建）
CREATE DATABASE IF NOT EXISTS factory_warehouse
DEFAULT CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

-- 2. 使用该数据库
USE factory_warehouse;

-- 为了方便重复执行，先关闭外键检查，再按依赖倒序删除旧表
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS stock_check_detail;
DROP TABLE IF EXISTS stock_check_main;
DROP TABLE IF EXISTS stock_ledger;
DROP TABLE IF EXISTS out_order_detail;
DROP TABLE IF EXISTS out_order_main;
DROP TABLE IF EXISTS in_order_detail;
DROP TABLE IF EXISTS in_order_main;
DROP TABLE IF EXISTS check_order;
DROP TABLE IF EXISTS po_detail;
DROP TABLE IF EXISTS po_main;
DROP TABLE IF EXISTS material_apply;
DROP TABLE IF EXISTS location;
DROP TABLE IF EXISTS warehouse;
DROP TABLE IF EXISTS material;
DROP TABLE IF EXISTS supplier;
DROP TABLE IF EXISTS material_type;
DROP TABLE IF EXISTS sys_emp;
DROP TABLE IF EXISTS sys_dept;

SET FOREIGN_KEY_CHECKS = 1;

-- =========================================================
-- 一、无外键依赖的基础表
-- =========================================================

-- 1. 部门表：存储工厂部门信息
CREATE TABLE sys_dept (
    dept_code CHAR(4) PRIMARY KEY COMMENT '部门编号',
    dept_name VARCHAR(50) NOT NULL COMMENT '部门名称',
    director_emp_code CHAR(6) COMMENT '部门负责人工号',
    dept_phone VARCHAR(20) COMMENT '部门联系电话',
    dept_status CHAR(2) NOT NULL DEFAULT '有效' COMMENT '部门状态：有效/禁用',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    remark VARCHAR(200) COMMENT '备注'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='部门表';

-- 2. 员工用户表：存储员工信息与系统登录账号
CREATE TABLE sys_emp (
    emp_code CHAR(6) PRIMARY KEY COMMENT '员工工号',
    emp_name VARCHAR(20) NOT NULL COMMENT '员工姓名',
    sex CHAR(2) COMMENT '性别：男/女',
    dept_code CHAR(4) NOT NULL COMMENT '所属部门编号，外键关联sys_dept.dept_code',
    post VARCHAR(20) COMMENT '岗位名称',
    phone VARCHAR(20) COMMENT '联系电话',
    entry_date DATE COMMENT '入职日期',
    account VARCHAR(20) NOT NULL UNIQUE COMMENT '系统登录账号',
    password VARCHAR(100) NOT NULL COMMENT '登录密码（MD5加密存储）',
    account_status CHAR(2) NOT NULL DEFAULT '启用' COMMENT '账号状态：启用/禁用',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_sys_emp_dept_code
        FOREIGN KEY (dept_code) REFERENCES sys_dept(dept_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='员工用户表';

-- 3. 物料分类表：存储物料层级分类
CREATE TABLE material_type (
    type_code CHAR(8) PRIMARY KEY COMMENT '分类编码',
    type_name VARCHAR(50) NOT NULL COMMENT '分类名称',
    parent_type_code CHAR(8) COMMENT '上级分类编码，外键关联自身type_code',
    type_level TINYINT NOT NULL COMMENT '分类层级：1-4级',
    type_status CHAR(2) NOT NULL DEFAULT '有效' COMMENT '分类状态：有效/禁用',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_material_type_parent_type_code
        FOREIGN KEY (parent_type_code) REFERENCES material_type(type_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='物料分类表';

-- 4. 供应商表：存储合作供应商全量信息
CREATE TABLE supplier (
    supplier_code CHAR(8) PRIMARY KEY COMMENT '供应商编码',
    supplier_name VARCHAR(100) NOT NULL COMMENT '供应商名称',
    credit_code VARCHAR(18) UNIQUE COMMENT '统一社会信用代码',
    address VARCHAR(200) COMMENT '供应商地址',
    contact VARCHAR(20) NOT NULL COMMENT '联系人',
    phone VARCHAR(20) NOT NULL COMMENT '联系电话',
    bank_account VARCHAR(50) COMMENT '银行账户',
    supplier_level CHAR(2) NOT NULL DEFAULT 'B' COMMENT '供应商等级：A/B/C级',
    coop_status VARCHAR(10) NOT NULL DEFAULT '合作中' COMMENT '合作状态：合作中/暂停/淘汰',
    entry_date DATE COMMENT '准入日期',
    remark VARCHAR(200) COMMENT '备注'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='供应商表';

-- 5. 物料基础表：存储生产物料全量档案
CREATE TABLE material (
    material_code CHAR(18) PRIMARY KEY COMMENT '物料编码',
    material_name VARCHAR(100) NOT NULL COMMENT '物料名称',
    spec VARCHAR(200) COMMENT '规格型号',
    type_code CHAR(8) NOT NULL COMMENT '物料分类编码，外键关联material_type.type_code',
    unit VARCHAR(10) NOT NULL COMMENT '计量单位',
    safe_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '安全库存数量',
    max_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '最高库存数量',
    min_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '最低库存数量',
    main_supplier_code CHAR(8) COMMENT '主供应商编码，外键关联supplier.supplier_code',
    ref_price DECIMAL(12,4) NOT NULL DEFAULT 0 COMMENT '参考采购单价',
    material_status CHAR(2) NOT NULL DEFAULT '有效' COMMENT '物料状态：有效/禁用',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_material_type_code
        FOREIGN KEY (type_code) REFERENCES material_type(type_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_material_main_supplier_code
        FOREIGN KEY (main_supplier_code) REFERENCES supplier(supplier_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='物料基础表';

-- 6. 仓库表：存储工厂仓库信息
CREATE TABLE warehouse (
    warehouse_code CHAR(3) PRIMARY KEY COMMENT '仓库编码',
    warehouse_name VARCHAR(50) NOT NULL COMMENT '仓库名称',
    address VARCHAR(200) COMMENT '仓库地址',
    director_emp_code CHAR(6) COMMENT '仓库负责人工号，外键关联sys_emp.emp_code',
    warehouse_type VARCHAR(10) COMMENT '仓库类型：原材料仓/成品仓/辅料仓',
    warehouse_status CHAR(2) NOT NULL DEFAULT '启用' COMMENT '仓库状态：启用/禁用',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_warehouse_director_emp_code
        FOREIGN KEY (director_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='仓库表';

-- 7. 库位表：存储仓库下的库位信息
CREATE TABLE location (
    location_code CHAR(10) PRIMARY KEY COMMENT '库位编码',
    warehouse_code CHAR(3) NOT NULL COMMENT '所属仓库编码，外键关联warehouse.warehouse_code',
    area_code VARCHAR(10) COMMENT '库区编码',
    location_type VARCHAR(10) COMMENT '库位类型',
    location_status CHAR(2) NOT NULL DEFAULT '可用' COMMENT '库位状态：可用/禁用',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_location_warehouse_code
        FOREIGN KEY (warehouse_code) REFERENCES warehouse(warehouse_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='库位表';

-- =========================================================
-- 二、有外键依赖的业务单据表
-- =========================================================

-- 8. 物料需求申请表：存储生产部物料需求申请单
CREATE TABLE material_apply (
    apply_no VARCHAR(14) PRIMARY KEY COMMENT '申请单号，格式：SQ+4位年+2位月+6位序号',
    dept_code CHAR(4) NOT NULL COMMENT '申请部门编码，外键关联sys_dept.dept_code',
    emp_code CHAR(6) NOT NULL COMMENT '申请人编码，外键关联sys_emp.emp_code',
    apply_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '申请日期',
    total_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '申请总数量',
    bill_status CHAR(2) NOT NULL DEFAULT '草稿' COMMENT '单据状态：草稿/待审/已审/驳回/作废',
    audit_emp_code CHAR(6) COMMENT '审核人编码，外键关联sys_emp.emp_code',
    audit_date DATETIME COMMENT '审核日期',
    audit_remark VARCHAR(200) COMMENT '审核意见',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_material_apply_dept_code
        FOREIGN KEY (dept_code) REFERENCES sys_dept(dept_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_material_apply_emp_code
        FOREIGN KEY (emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_material_apply_audit_emp_code
        FOREIGN KEY (audit_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='物料需求申请表';

-- 9. 采购订单主表：存储采购订单核心信息
CREATE TABLE po_main (
    po_no VARCHAR(14) PRIMARY KEY COMMENT '采购订单号，格式：CG+4位年+2位月+6位序号',
    supplier_code CHAR(8) NOT NULL COMMENT '供应商编码，外键关联supplier.supplier_code',
    order_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '订单日期',
    require_arrive_date DATE COMMENT '要求到货日期',
    total_amount DECIMAL(14,2) NOT NULL DEFAULT 0 COMMENT '订单总金额',
    create_emp_code CHAR(6) NOT NULL COMMENT '制单人编码，外键关联sys_emp.emp_code',
    create_dept_code CHAR(4) NOT NULL COMMENT '制单部门编码，外键关联sys_dept.dept_code',
    audit_emp_code CHAR(6) COMMENT '审核人编码，外键关联sys_emp.emp_code',
    audit_date DATETIME COMMENT '审核日期',
    bill_status CHAR(2) NOT NULL DEFAULT '草稿' COMMENT '单据状态：草稿/待审/已审/驳回/关闭',
    payment_term VARCHAR(50) COMMENT '付款条件',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_po_main_supplier_code
        FOREIGN KEY (supplier_code) REFERENCES supplier(supplier_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_po_main_create_emp_code
        FOREIGN KEY (create_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_po_main_create_dept_code
        FOREIGN KEY (create_dept_code) REFERENCES sys_dept(dept_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_po_main_audit_emp_code
        FOREIGN KEY (audit_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='采购订单主表';

-- 10. 采购订单明细表：存储采购订单物料明细
CREATE TABLE po_detail (
    detail_id INT AUTO_INCREMENT PRIMARY KEY COMMENT '明细自增ID',
    po_no VARCHAR(14) NOT NULL COMMENT '采购订单号，外键关联po_main.po_no',
    material_code CHAR(18) NOT NULL COMMENT '物料编码，外键关联material.material_code',
    order_qty DECIMAL(10,2) NOT NULL COMMENT '订单数量',
    price DECIMAL(12,4) NOT NULL COMMENT '采购单价',
    amount DECIMAL(14,2) NOT NULL COMMENT '明细金额',
    arrive_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '已到货数量',
    un_arrive_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '未到货数量',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_po_detail_po_no
        FOREIGN KEY (po_no) REFERENCES po_main(po_no)
        ON UPDATE RESTRICT ON DELETE CASCADE,
    CONSTRAINT fk_po_detail_material_code
        FOREIGN KEY (material_code) REFERENCES material(material_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='采购订单明细表';

-- 11. 质检单表：存储物料到货质检单
CREATE TABLE check_order (
    check_no VARCHAR(14) PRIMARY KEY COMMENT '质检单号，格式：ZJ+4位年+2位月+6位序号',
    rel_po_no VARCHAR(14) NOT NULL COMMENT '关联采购订单号，外键关联po_main.po_no',
    arrive_date DATE COMMENT '到货日期',
    check_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '质检日期',
    create_emp_code CHAR(6) NOT NULL COMMENT '制单人编码，外键关联sys_emp.emp_code',
    check_emp_code CHAR(6) NOT NULL COMMENT '质检人编码，外键关联sys_emp.emp_code',
    audit_emp_code CHAR(6) COMMENT '审核人编码，外键关联sys_emp.emp_code',
    bill_status VARCHAR(10) NOT NULL DEFAULT '待检' COMMENT '单据状态：待检/检验中/已完成',
    check_result VARCHAR(10) COMMENT '质检结果：合格/不合格',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_check_order_rel_po_no
        FOREIGN KEY (rel_po_no) REFERENCES po_main(po_no)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_check_order_create_emp_code
        FOREIGN KEY (create_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_check_order_check_emp_code
        FOREIGN KEY (check_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_check_order_audit_emp_code
        FOREIGN KEY (audit_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='质检单表';

-- 12. 入库单主表：存储物料入库单核心信息
CREATE TABLE in_order_main (
    in_no VARCHAR(14) PRIMARY KEY COMMENT '入库单号，格式：RK+4位年+2位月+6位序号',
    rel_po_no VARCHAR(14) NOT NULL COMMENT '关联采购订单号，外键关联po_main.po_no',
    rel_check_no VARCHAR(14) NOT NULL COMMENT '关联质检单号，外键关联check_order.check_no',
    supplier_code CHAR(8) NOT NULL COMMENT '供应商编码，外键关联supplier.supplier_code',
    in_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库日期',
    warehouse_code CHAR(3) NOT NULL COMMENT '入库仓库编码，外键关联warehouse.warehouse_code',
    total_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '入库总数量',
    create_emp_code CHAR(6) NOT NULL COMMENT '制单人编码，外键关联sys_emp.emp_code',
    audit_emp_code CHAR(6) COMMENT '审核人编码，外键关联sys_emp.emp_code',
    audit_date DATETIME COMMENT '审核日期',
    bill_status CHAR(2) NOT NULL DEFAULT '草稿' COMMENT '单据状态：草稿/待审/已审/作废',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_in_order_main_rel_po_no
        FOREIGN KEY (rel_po_no) REFERENCES po_main(po_no)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_in_order_main_rel_check_no
        FOREIGN KEY (rel_check_no) REFERENCES check_order(check_no)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_in_order_main_supplier_code
        FOREIGN KEY (supplier_code) REFERENCES supplier(supplier_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_in_order_main_warehouse_code
        FOREIGN KEY (warehouse_code) REFERENCES warehouse(warehouse_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_in_order_main_create_emp_code
        FOREIGN KEY (create_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_in_order_main_audit_emp_code
        FOREIGN KEY (audit_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='入库单主表';

-- 13. 入库单明细表：存储入库单物料明细
CREATE TABLE in_order_detail (
    detail_id INT AUTO_INCREMENT PRIMARY KEY COMMENT '明细自增ID',
    in_no VARCHAR(14) NOT NULL COMMENT '入库单号，外键关联in_order_main.in_no',
    material_code CHAR(18) NOT NULL COMMENT '物料编码，外键关联material.material_code',
    in_qty DECIMAL(10,2) NOT NULL COMMENT '入库数量',
    location_code CHAR(10) NOT NULL COMMENT '入库库位编码，外键关联location.location_code',
    unit_price DECIMAL(12,4) NOT NULL COMMENT '入库单价',
    total_price DECIMAL(14,2) NOT NULL COMMENT '入库总金额',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_in_order_detail_in_no
        FOREIGN KEY (in_no) REFERENCES in_order_main(in_no)
        ON UPDATE RESTRICT ON DELETE CASCADE,
    CONSTRAINT fk_in_order_detail_material_code
        FOREIGN KEY (material_code) REFERENCES material(material_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_in_order_detail_location_code
        FOREIGN KEY (location_code) REFERENCES location(location_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='入库单明细表';

-- 14. 出库单主表：存储物料出库单核心信息
CREATE TABLE out_order_main (
    out_no VARCHAR(14) PRIMARY KEY COMMENT '出库单号，格式：CK+4位年+2位月+6位序号',
    rel_apply_no VARCHAR(14) COMMENT '关联领料申请单号，外键关联material_apply.apply_no',
    dept_code CHAR(4) NOT NULL COMMENT '领用部门编码，外键关联sys_dept.dept_code',
    out_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '出库日期',
    warehouse_code CHAR(3) NOT NULL COMMENT '出库仓库编码，外键关联warehouse.warehouse_code',
    total_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '出库总数量',
    create_emp_code CHAR(6) NOT NULL COMMENT '制单人编码，外键关联sys_emp.emp_code',
    audit_emp_code CHAR(6) COMMENT '审核人编码，外键关联sys_emp.emp_code',
    audit_date DATETIME COMMENT '审核日期',
    bill_status CHAR(2) NOT NULL DEFAULT '草稿' COMMENT '单据状态：草稿/待审/已审/作废',
    out_type VARCHAR(20) NOT NULL DEFAULT '生产领料' COMMENT '出库类型：生产领料/样品出库/报废出库/盘亏出库',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_out_order_main_rel_apply_no
        FOREIGN KEY (rel_apply_no) REFERENCES material_apply(apply_no)
        ON UPDATE RESTRICT ON DELETE SET NULL,
    CONSTRAINT fk_out_order_main_dept_code
        FOREIGN KEY (dept_code) REFERENCES sys_dept(dept_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_out_order_main_warehouse_code
        FOREIGN KEY (warehouse_code) REFERENCES warehouse(warehouse_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_out_order_main_create_emp_code
        FOREIGN KEY (create_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_out_order_main_audit_emp_code
        FOREIGN KEY (audit_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='出库单主表';

-- 15. 出库单明细表：存储出库单物料明细
CREATE TABLE out_order_detail (
    detail_id INT AUTO_INCREMENT PRIMARY KEY COMMENT '明细自增ID',
    out_no VARCHAR(14) NOT NULL COMMENT '出库单号，外键关联out_order_main.out_no',
    material_code CHAR(18) NOT NULL COMMENT '物料编码，外键关联material.material_code',
    out_qty DECIMAL(10,2) NOT NULL COMMENT '出库数量',
    location_code CHAR(10) NOT NULL COMMENT '出库库位编码，外键关联location.location_code',
    unit_price DECIMAL(12,4) NOT NULL COMMENT '出库单价',
    total_price DECIMAL(14,2) NOT NULL COMMENT '出库总金额',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_out_order_detail_out_no
        FOREIGN KEY (out_no) REFERENCES out_order_main(out_no)
        ON UPDATE RESTRICT ON DELETE CASCADE,
    CONSTRAINT fk_out_order_detail_material_code
        FOREIGN KEY (material_code) REFERENCES material(material_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_out_order_detail_location_code
        FOREIGN KEY (location_code) REFERENCES location(location_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='出库单明细表';

-- 16. 库存台账表：存储物料库存收发存流水，核心账表
CREATE TABLE stock_ledger (
    ledger_id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '台账流水ID',
    material_code CHAR(18) NOT NULL COMMENT '物料编码，外键关联material.material_code',
    warehouse_code CHAR(3) NOT NULL COMMENT '仓库编码，外键关联warehouse.warehouse_code',
    location_code CHAR(10) NOT NULL COMMENT '库位编码，外键关联location.location_code',
    in_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '入库数量',
    out_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '出库数量',
    balance_qty DECIMAL(10,2) NOT NULL COMMENT '结存数量',
    occur_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发生时间',
    rel_bill_no VARCHAR(14) COMMENT '关联业务单据号',
    rel_bill_type VARCHAR(20) COMMENT '关联单据类型：采购入库/生产出库/盘盈/盘亏',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_stock_ledger_material_code
        FOREIGN KEY (material_code) REFERENCES material(material_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_stock_ledger_warehouse_code
        FOREIGN KEY (warehouse_code) REFERENCES warehouse(warehouse_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_stock_ledger_location_code
        FOREIGN KEY (location_code) REFERENCES location(location_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='库存台账表';

-- 17. 盘点单主表：存储库存盘点单核心信息
CREATE TABLE stock_check_main (
    check_no VARCHAR(14) PRIMARY KEY COMMENT '盘点单号，格式：PD+4位年+2位月+6位序号',
    warehouse_code CHAR(3) NOT NULL COMMENT '盘点仓库编码，外键关联warehouse.warehouse_code',
    check_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '盘点日期',
    check_type VARCHAR(20) NOT NULL DEFAULT '全盘' COMMENT '盘点类型：全盘/抽盘',
    create_emp_code CHAR(6) NOT NULL COMMENT '制单人编码，外键关联sys_emp.emp_code',
    audit_emp_code CHAR(6) COMMENT '审核人编码，外键关联sys_emp.emp_code',
    audit_date DATETIME COMMENT '审核日期',
    bill_status VARCHAR(10) NOT NULL DEFAULT '草稿' COMMENT '单据状态：草稿/盘点中/已审核/作废',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_stock_check_main_warehouse_code
        FOREIGN KEY (warehouse_code) REFERENCES warehouse(warehouse_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_stock_check_main_create_emp_code
        FOREIGN KEY (create_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_stock_check_main_audit_emp_code
        FOREIGN KEY (audit_emp_code) REFERENCES sys_emp(emp_code)
        ON UPDATE RESTRICT ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='盘点单主表';

-- 18. 盘点单明细表：存储盘点单物料明细
CREATE TABLE stock_check_detail (
    detail_id INT AUTO_INCREMENT PRIMARY KEY COMMENT '明细自增ID',
    check_no VARCHAR(14) NOT NULL COMMENT '盘点单号，外键关联stock_check_main.check_no',
    material_code CHAR(18) NOT NULL COMMENT '物料编码，外键关联material.material_code',
    location_code CHAR(10) NOT NULL COMMENT '库位编码，外键关联location.location_code',
    system_qty DECIMAL(10,2) NOT NULL COMMENT '系统账面数量',
    actual_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '实际盘点数量',
    profit_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '盘盈数量',
    loss_qty DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '盘亏数量',
    remark VARCHAR(200) COMMENT '备注',
    CONSTRAINT fk_stock_check_detail_check_no
        FOREIGN KEY (check_no) REFERENCES stock_check_main(check_no)
        ON UPDATE RESTRICT ON DELETE CASCADE,
    CONSTRAINT fk_stock_check_detail_material_code
        FOREIGN KEY (material_code) REFERENCES material(material_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_stock_check_detail_location_code
        FOREIGN KEY (location_code) REFERENCES location(location_code)
        ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='盘点单明细表';

-- 建议：为常用查询字段创建索引，提升列表页和报表页性能
CREATE INDEX idx_po_main_order_date ON po_main(order_date);
CREATE INDEX idx_check_order_check_date ON check_order(check_date);
CREATE INDEX idx_in_order_main_in_date ON in_order_main(in_date);
CREATE INDEX idx_out_order_main_out_date ON out_order_main(out_date);
CREATE INDEX idx_stock_ledger_material_date ON stock_ledger(material_code, occur_date);
CREATE INDEX idx_stock_ledger_wh_loc ON stock_ledger(warehouse_code, location_code);

-- 脚本结束
