-- =========================================================
-- 中小型制造工厂物资采购与仓储管理系统 - 测试数据脚本
-- 适用数据库：MySQL 8.0
-- 使用方式：先执行 create_tables.sql，再执行本文件
-- =========================================================

USE factory_warehouse;

-- 为避免重复导入报外键错误，先关闭外键检查
SET FOREIGN_KEY_CHECKS = 0;

-- 先清理业务数据（按依赖逆序）
DELETE FROM stock_check_detail;
DELETE FROM stock_check_main;
DELETE FROM stock_ledger;
DELETE FROM out_order_detail;
DELETE FROM out_order_main;
DELETE FROM in_order_detail;
DELETE FROM in_order_main;
DELETE FROM check_order;
DELETE FROM po_detail;
DELETE FROM po_main;
DELETE FROM material_apply;

-- 再清理主数据
DELETE FROM location;
DELETE FROM warehouse;
DELETE FROM material;
DELETE FROM supplier;
DELETE FROM material_type;
DELETE FROM sys_emp;
DELETE FROM sys_dept;

SET FOREIGN_KEY_CHECKS = 1;

-- =========================================================
-- 1. 部门测试数据
-- =========================================================
INSERT INTO sys_dept (dept_code, dept_name, director_emp_code, dept_phone, dept_status, remark) VALUES
('D001', '生产部', NULL, '0755-80010001', '有效', '负责生产计划执行与领料'),
('D002', '采购部', NULL, '0755-80010002', '有效', '负责供应商管理与采购下单'),
('D003', '仓储部', NULL, '0755-80010003', '有效', '负责入库、出库、盘点、台账管理'),
('D004', '质检部', NULL, '0755-80010004', '有效', '负责来料质检与质量判定'),
('D005', '财务部', NULL, '0755-80010005', '有效', '负责付款审批与成本核算'),
('D006', '总经理室', NULL, '0755-80010006', '有效', '负责关键业务审批');

-- =========================================================
-- 2. 员工与登录账号测试数据
-- 密码统一演示为 123456，MD5 值：e10adc3949ba59abbe56e057f20f883e
-- =========================================================
INSERT INTO sys_emp (emp_code, emp_name, sex, dept_code, post, phone, entry_date, account, password, account_status, remark) VALUES
('E00001', '系统管理员', '男', 'D006', '系统管理员', '13800000001', '2024-01-01', 'admin', 'e10adc3949ba59abbe56e057f20f883e', '启用', '默认管理员账号'),
('E00002', '张采购', '女', 'D002', '采购专员', '13800000002', '2024-02-01', 'buyer01', 'e10adc3949ba59abbe56e057f20f883e', '启用', '采购业务测试账号'),
('E00003', '李仓管', '男', 'D003', '仓管员', '13800000003', '2024-02-01', 'store01', 'e10adc3949ba59abbe56e057f20f883e', '启用', '仓储业务测试账号'),
('E00004', '王质检', '女', 'D004', '质检员', '13800000004', '2024-02-01', 'qc01', 'e10adc3949ba59abbe56e057f20f883e', '启用', '质检业务测试账号'),
('E00005', '赵财务', '女', 'D005', '会计', '13800000005', '2024-02-01', 'finance01', 'e10adc3949ba59abbe56e057f20f883e', '启用', '财务业务测试账号'),
('E00006', '陈生产', '男', 'D001', '生产计划员', '13800000006', '2024-02-01', 'prod01', 'e10adc3949ba59abbe56e057f20f883e', '启用', '生产业务测试账号');

-- 回写部门负责人（因为部门表本身不做外键约束，这里仅做信息补充）
UPDATE sys_dept SET director_emp_code = 'E00006' WHERE dept_code = 'D001';
UPDATE sys_dept SET director_emp_code = 'E00002' WHERE dept_code = 'D002';
UPDATE sys_dept SET director_emp_code = 'E00003' WHERE dept_code = 'D003';
UPDATE sys_dept SET director_emp_code = 'E00004' WHERE dept_code = 'D004';
UPDATE sys_dept SET director_emp_code = 'E00005' WHERE dept_code = 'D005';
UPDATE sys_dept SET director_emp_code = 'E00001' WHERE dept_code = 'D006';

-- =========================================================
-- 3. 物料分类测试数据（四级层级示例）
-- =========================================================
INSERT INTO material_type (type_code, type_name, parent_type_code, type_level, type_status, remark) VALUES
('MT000001', '原材料', NULL, 1, '有效', '一级分类'),
('MT000002', '电子元件', 'MT000001', 2, '有效', '二级分类'),
('MT000003', '电阻电容', 'MT000002', 3, '有效', '三级分类'),
('MT000004', '结构件', 'MT000001', 2, '有效', '二级分类'),
('MT000005', '紧固件', 'MT000004', 3, '有效', '三级分类'),
('MT000006', '辅料', NULL, 1, '有效', '一级分类'),
('MT000007', '包装辅料', 'MT000006', 2, '有效', '二级分类'),
('MT000008', '标签类', 'MT000007', 3, '有效', '三级分类');

-- =========================================================
-- 4. 供应商测试数据
-- =========================================================
INSERT INTO supplier (supplier_code, supplier_name, credit_code, address, contact, phone, bank_account, supplier_level, coop_status, entry_date, remark) VALUES
('S0000001', '深圳优采电子有限公司', '91440300MA5FXXXX01', '深圳市宝安区工业大道88号', '刘经理', '0755-30010001', '6222 8888 0001', 'A', '合作中', '2024-01-10', '核心供应商'),
('S0000002', '东莞精密结构件有限公司', '91441900MA5FXXXX02', '东莞市长安镇制造路66号', '陈经理', '0769-30010002', '6222 8888 0002', 'B', '合作中', '2024-01-15', '结构件长期合作'),
('S0000003', '广州包装材料有限公司', '91440100MA5FXXXX03', '广州市番禺区仓储路18号', '黄经理', '020-30010003', '6222 8888 0003', 'B', '合作中', '2024-01-20', '包装辅料供应');

-- =========================================================
-- 5. 物料基础测试数据
-- =========================================================
INSERT INTO material (material_code, material_name, spec, type_code, unit, safe_qty, max_qty, min_qty, main_supplier_code, ref_price, material_status, remark) VALUES
('M2026000000000001', '贴片电阻 10K', '0603 精度1%', 'MT000003', 'PCS', 5000.00, 50000.00, 2000.00, 'S0000001', 0.0250, '有效', '常用电子元件'),
('M2026000000000002', '贴片电容 0.1uF', '0603 X7R 16V', 'MT000003', 'PCS', 5000.00, 50000.00, 2000.00, 'S0000001', 0.0300, '有效', '常用电子元件'),
('M2026000000000003', '不锈钢螺丝 M3', 'M3*8 十字盘头', 'MT000005', 'PCS', 2000.00, 20000.00, 500.00, 'S0000002', 0.1500, '有效', '结构固定件'),
('M2026000000000004', '产品外箱', '5层瓦楞 320*240*180', 'MT000007', 'PCS', 300.00, 3000.00, 100.00, 'S0000003', 2.5000, '有效', '成品包装箱'),
('M2026000000000005', '二维码标签', '50*30mm 热敏标签', 'MT000008', '张', 1000.00, 10000.00, 300.00, 'S0000003', 0.0800, '有效', '包装标签');

-- =========================================================
-- 6. 仓库、库位测试数据
-- =========================================================
INSERT INTO warehouse (warehouse_code, warehouse_name, address, director_emp_code, warehouse_type, warehouse_status, remark) VALUES
('W01', '原材料一仓', '深圳工厂A栋1楼', 'E00003', '原材料仓', '启用', '主要存放电子元件与结构件'),
('W02', '辅料仓', '深圳工厂A栋2楼', 'E00003', '辅料仓', '启用', '主要存放包装与辅料'),
('W03', '成品仓', '深圳工厂B栋1楼', 'E00003', '成品仓', '启用', '存放完工成品');

INSERT INTO location (location_code, warehouse_code, area_code, location_type, location_status, remark) VALUES
('W01-A-001', 'W01', 'A区', '货架位', '可用', '电子元件区'),
('W01-A-002', 'W01', 'A区', '货架位', '可用', '电子元件区'),
('W01-B-001', 'W01', 'B区', '托盘位', '可用', '结构件区'),
('W02-A-001', 'W02', 'A区', '货架位', '可用', '包装材料区'),
('W02-A-002', 'W02', 'A区', '货架位', '可用', '包装材料区'),
('W03-A-001', 'W03', 'A区', '托盘位', '可用', '成品区');

-- =========================================================
-- 7. 业务流程样例数据（便于直接演示采购-质检-入库-出库闭环）
-- =========================================================

-- 7.1 物料需求申请单（生产部发起）
INSERT INTO material_apply (apply_no, dept_code, emp_code, apply_date, total_qty, bill_status, audit_emp_code, audit_date, audit_remark, remark) VALUES
('SQ202604000001', 'D001', 'E00006', NOW(), 15000.00, '已审', 'E00001', NOW(), '同意采购', '4月生产计划领料申请');

-- 7.2 采购订单主单与明细
INSERT INTO po_main (po_no, supplier_code, order_date, require_arrive_date, total_amount, create_emp_code, create_dept_code, audit_emp_code, audit_date, bill_status, payment_term, remark) VALUES
('CG202604000001', 'S0000001', NOW(), DATE_ADD(CURDATE(), INTERVAL 7 DAY), 825.00, 'E00002', 'D002', 'E00001', NOW(), '已审', '月结30天', '根据生产申请采购电子元件');

INSERT INTO po_detail (po_no, material_code, order_qty, price, amount, arrive_qty, un_arrive_qty, remark) VALUES
('CG202604000001', 'M2026000000000001', 15000.00, 0.0250, 375.00, 15000.00, 0.00, '已全部到货'),
('CG202604000001', 'M2026000000000002', 15000.00, 0.0300, 450.00, 15000.00, 0.00, '已全部到货');

-- 7.3 质检单（采购审核后才能建质检单）
INSERT INTO check_order (check_no, rel_po_no, arrive_date, check_date, create_emp_code, check_emp_code, audit_emp_code, bill_status, check_result, remark) VALUES
('ZJ202604000001', 'CG202604000001', CURDATE(), NOW(), 'E00002', 'E00004', 'E00001', '已完成', '合格', '来料抽检合格，可入库');

-- 7.4 入库单主单与明细（质检合格后入库）
INSERT INTO in_order_main (in_no, rel_po_no, rel_check_no, supplier_code, in_date, warehouse_code, total_qty, create_emp_code, audit_emp_code, audit_date, bill_status, remark) VALUES
('RK202604000001', 'CG202604000001', 'ZJ202604000001', 'S0000001', NOW(), 'W01', 30000.00, 'E00003', 'E00001', NOW(), '已审', '质检合格后入库');

INSERT INTO in_order_detail (in_no, material_code, in_qty, location_code, unit_price, total_price, remark) VALUES
('RK202604000001', 'M2026000000000001', 15000.00, 'W01-A-001', 0.0250, 375.00, '电子元件入库'),
('RK202604000001', 'M2026000000000002', 15000.00, 'W01-A-002', 0.0300, 450.00, '电子元件入库');

-- 入库后形成库存台账（结存数量是演示值）
INSERT INTO stock_ledger (material_code, warehouse_code, location_code, in_qty, out_qty, balance_qty, occur_date, rel_bill_no, rel_bill_type, remark) VALUES
('M2026000000000001', 'W01', 'W01-A-001', 15000.00, 0.00, 15000.00, NOW(), 'RK202604000001', '采购入库', '入库审核后自动记账演示'),
('M2026000000000002', 'W01', 'W01-A-002', 15000.00, 0.00, 15000.00, NOW(), 'RK202604000001', '采购入库', '入库审核后自动记账演示');

-- 7.5 出库单主单与明细（生产领料）
INSERT INTO out_order_main (out_no, rel_apply_no, dept_code, out_date, warehouse_code, total_qty, create_emp_code, audit_emp_code, audit_date, bill_status, out_type, remark) VALUES
('CK202604000001', 'SQ202604000001', 'D001', NOW(), 'W01', 5000.00, 'E00003', 'E00001', NOW(), '已审', '生产领料', '生产线4月第一批领料');

INSERT INTO out_order_detail (out_no, material_code, out_qty, location_code, unit_price, total_price, remark) VALUES
('CK202604000001', 'M2026000000000001', 3000.00, 'W01-A-001', 0.0250, 75.00, 'SMT线领料'),
('CK202604000001', 'M2026000000000002', 2000.00, 'W01-A-002', 0.0300, 60.00, 'SMT线领料');

-- 出库后继续写库存台账（结存数量为演示值）
INSERT INTO stock_ledger (material_code, warehouse_code, location_code, in_qty, out_qty, balance_qty, occur_date, rel_bill_no, rel_bill_type, remark) VALUES
('M2026000000000001', 'W01', 'W01-A-001', 0.00, 3000.00, 12000.00, NOW(), 'CK202604000001', '生产出库', '出库审核后自动记账演示'),
('M2026000000000002', 'W01', 'W01-A-002', 0.00, 2000.00, 13000.00, NOW(), 'CK202604000001', '生产出库', '出库审核后自动记账演示');

-- 7.6 库存盘点单主单与明细
INSERT INTO stock_check_main (check_no, warehouse_code, check_date, check_type, create_emp_code, audit_emp_code, audit_date, bill_status, remark) VALUES
('PD202604000001', 'W01', NOW(), '全盘', 'E00003', 'E00001', NOW(), '已审核', '月度盘点');

INSERT INTO stock_check_detail (check_no, material_code, location_code, system_qty, actual_qty, profit_qty, loss_qty, remark) VALUES
('PD202604000001', 'M2026000000000001', 'W01-A-001', 12000.00, 11980.00, 0.00, 20.00, '抽样发现少20PCS'),
('PD202604000001', 'M2026000000000002', 'W01-A-002', 13000.00, 13010.00, 10.00, 0.00, '盘盈10PCS');

-- 盘点差异写入台账（演示用途）
INSERT INTO stock_ledger (material_code, warehouse_code, location_code, in_qty, out_qty, balance_qty, occur_date, rel_bill_no, rel_bill_type, remark) VALUES
('M2026000000000001', 'W01', 'W01-A-001', 0.00, 20.00, 11980.00, NOW(), 'PD202604000001', '盘亏', '盘点调整'),
('M2026000000000002', 'W01', 'W01-A-002', 10.00, 0.00, 13010.00, NOW(), 'PD202604000001', '盘盈', '盘点调整');

-- 脚本结束
