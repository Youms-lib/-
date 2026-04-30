# -*- coding: utf-8 -*-
"""
中小型制造工厂物资采购与仓储管理系统 - Flask 主程序
====================================================
本文件是整个项目的后端入口，主要负责：
1. 用户登录、退出、登录状态校验
2. 所有页面路由（系统管理、基础资料、采购、库存、报表）
3. 所有 AJAX 接口（新增、修改、删除、审核、查询）
4. 关键业务闭环控制：
   - 采购订单审核后才能生成质检单和入库单
   - 入库单审核后自动写入库存台账
   - 出库单审核前校验库存是否充足，不足时禁止审核
"""

import hashlib
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from functools import wraps

import pymysql
from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from config import Config

# ---------------------------
# Flask 应用初始化
# ---------------------------
app = Flask(__name__)
app.config.from_object(Config)


# ---------------------------
# 通用工具函数
# ---------------------------
def md5_text(plain_text: str) -> str:
    """把明文密码转成 MD5 密文（与数据库存储格式保持一致）。"""
    return hashlib.md5(plain_text.encode("utf-8")).hexdigest()


def serializable_value(value):
    """把 Decimal、datetime 等类型转换成前端可识别的字符串。"""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, list):
        return [serializable_value(item) for item in value]
    if isinstance(value, dict):
        return {k: serializable_value(v) for k, v in value.items()}
    return value


def json_ok(message="操作成功", data=None):
    """统一成功返回格式。"""
    return jsonify({"success": True, "message": message, "data": serializable_value(data)})


def json_fail(message="操作失败", data=None):
    """统一失败返回格式。"""
    return jsonify({"success": False, "message": message, "data": serializable_value(data)})


# ---------------------------
# 数据库连接与事务工具
# ---------------------------
def get_conn():
    """创建 MySQL 连接。"""
    return pymysql.connect(
        host=app.config["DB_HOST"],
        port=app.config["DB_PORT"],
        user=app.config["DB_USER"],
        password=app.config["DB_PASSWORD"],
        database=app.config["DB_NAME"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


@contextmanager
def db_cursor():
    """数据库游标上下文：自动关闭连接，异常时自动回滚。"""
    conn = get_conn()
    cursor = conn.cursor()
    try:
        yield conn, cursor
    finally:
        cursor.close()
        conn.close()


def login_required(func):
    """登录校验装饰器：未登录用户自动跳转到登录页。"""

    @wraps(func)
    def wrapper(*args, **kwargs):
        if "emp_code" not in session:
            return redirect(url_for("login"))
        return func(*args, **kwargs)

    return wrapper


def get_current_user():
    """从 session 中获取当前登录用户信息。"""
    return {
        "emp_code": session.get("emp_code"),
        "emp_name": session.get("emp_name"),
        "dept_code": session.get("dept_code"),
        "account": session.get("account"),
    }


def generate_bill_no(cursor, prefix, table_name, field_name):
    """
    生成单据号，格式：前缀 + 年月 + 6位流水号。
    示例：CG202604000001
    """
    ym = datetime.now().strftime("%Y%m")
    like_code = f"{prefix}{ym}%"
    sql = f"SELECT {field_name} AS bill_no FROM {table_name} WHERE {field_name} LIKE %s ORDER BY {field_name} DESC LIMIT 1"
    cursor.execute(sql, (like_code,))
    row = cursor.fetchone()
    if row:
        last_no = row["bill_no"]
        seq = int(last_no[-6:]) + 1
    else:
        seq = 1
    return f"{prefix}{ym}{seq:06d}"


def recalc_total(cursor, detail_table, main_table, bill_field, total_field, bill_no, qty_field):
    """根据明细表重新计算主表总数量/总金额，防止手工录入误差。"""
    sql_sum = f"SELECT IFNULL(SUM({qty_field}), 0) AS total_value FROM {detail_table} WHERE {bill_field}=%s"
    cursor.execute(sql_sum, (bill_no,))
    total_value = cursor.fetchone()["total_value"]

    sql_update = f"UPDATE {main_table} SET {total_field}=%s WHERE {bill_field}=%s"
    cursor.execute(sql_update, (total_value, bill_no))


def get_current_balance(cursor, material_code, warehouse_code, location_code):
    """查询某物料在某仓库某库位的最新结存数量（按最新台账）。"""
    sql = """
        SELECT balance_qty
        FROM stock_ledger
        WHERE material_code=%s AND warehouse_code=%s AND location_code=%s
        ORDER BY ledger_id DESC
        LIMIT 1
    """
    cursor.execute(sql, (material_code, warehouse_code, location_code))
    row = cursor.fetchone()
    return float(row["balance_qty"]) if row else 0.0


def append_stock_ledger(
    cursor,
    material_code,
    warehouse_code,
    location_code,
    in_qty,
    out_qty,
    rel_bill_no,
    rel_bill_type,
    remark,
):
    """写入库存台账流水，并自动计算新的结存数量。"""
    prev_balance = get_current_balance(cursor, material_code, warehouse_code, location_code)
    new_balance = prev_balance + float(in_qty) - float(out_qty)

    sql = """
        INSERT INTO stock_ledger(
            material_code, warehouse_code, location_code,
            in_qty, out_qty, balance_qty,
            occur_date, rel_bill_no, rel_bill_type, remark
        ) VALUES (%s, %s, %s, %s, %s, %s, NOW(), %s, %s, %s)
    """
    cursor.execute(
        sql,
        (
            material_code,
            warehouse_code,
            location_code,
            in_qty,
            out_qty,
            new_balance,
            rel_bill_no,
            rel_bill_type,
            remark,
        ),
    )
    return new_balance


def append_audit_remark(old_remark, audit_text):
    """把审批意见追加到备注字段里，保留历史记录。"""
    old = old_remark or ""
    if old:
        return f"{old} | {audit_text}"
    return audit_text


# ---------------------------
# 页面路由（模板渲染）
# ---------------------------
@app.route("/")
def root():
    """根路由：已登录进入首页，未登录进入登录页。"""
    if "emp_code" in session:
        return redirect(url_for("index"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """登录页面 + 登录提交。"""
    if request.method == "GET":
        return render_template("login.html")

    account = (request.form.get("account") or "").strip()
    password = request.form.get("password") or ""

    if not account or not password:
        return json_fail("账号和密码不能为空")

    try:
        with db_cursor() as (_, cursor):
            sql = """
                SELECT emp_code, emp_name, dept_code, account, account_status, password
                FROM sys_emp
                WHERE account=%s
                LIMIT 1
            """
            cursor.execute(sql, (account,))
            user = cursor.fetchone()

        if not user:
            return json_fail("账号不存在")

        if user["account_status"] != "启用":
            return json_fail("账号已禁用，请联系管理员")

        if user["password"] != md5_text(password):
            return json_fail("密码错误")

        session["emp_code"] = user["emp_code"]
        session["emp_name"] = user["emp_name"]
        session["dept_code"] = user["dept_code"]
        session["account"] = user["account"]

        return json_ok("登录成功", {"redirect": url_for("index")})
    except Exception as exc:
        return json_fail(f"登录失败：{exc}")


@app.route("/logout")
def logout():
    """退出登录并清空会话。"""
    session.clear()
    return redirect(url_for("login"))


@app.route("/index")
@login_required
def index():
    """系统首页。"""
    return render_template("index.html", current_user=get_current_user())


@app.route("/system/dept")
@login_required
def dept_page():
    return render_template("system/dept_list.html", current_user=get_current_user())


@app.route("/system/emp")
@login_required
def emp_page():
    return render_template("system/emp_list.html", current_user=get_current_user())


@app.route("/base/material-type")
@login_required
def material_type_page():
    return render_template("base_data/material_type_list.html", current_user=get_current_user())


@app.route("/base/material")
@login_required
def material_page():
    return render_template("base_data/material_list.html", current_user=get_current_user())


@app.route("/base/supplier")
@login_required
def supplier_page():
    return render_template("base_data/supplier_list.html", current_user=get_current_user())


@app.route("/base/warehouse")
@login_required
def warehouse_page():
    return render_template("base_data/warehouse_list.html", current_user=get_current_user())


@app.route("/purchase/apply")
@login_required
def apply_page():
    return render_template("purchase/apply_list.html", current_user=get_current_user())


@app.route("/purchase/po")
@login_required
def po_page():
    return render_template("purchase/po_list.html", current_user=get_current_user())


@app.route("/purchase/po/add")
@login_required
def po_add_page():
    return render_template("purchase/po_add.html", current_user=get_current_user())


@app.route("/stock/in-order")
@login_required
def in_order_page():
    return render_template("stock/in_order_list.html", current_user=get_current_user())


@app.route("/stock/out-order")
@login_required
def out_order_page():
    return render_template("stock/out_order_list.html", current_user=get_current_user())


@app.route("/stock/ledger")
@login_required
def stock_ledger_page():
    return render_template("stock/stock_ledger.html", current_user=get_current_user())


@app.route("/stock/check")
@login_required
def stock_check_page():
    return render_template("stock/stock_check_list.html", current_user=get_current_user())


@app.route("/report/purchase")
@login_required
def purchase_report_page():
    return render_template("report/purchase_report.html", current_user=get_current_user())


@app.route("/report/stock")
@login_required
def stock_report_page():
    return render_template("report/stock_report.html", current_user=get_current_user())


# ---------------------------
# 公共下拉数据接口
# ---------------------------
@app.route("/api/options", methods=["GET"])
@login_required
def options_api():
    """给前端表单下拉框提供公共基础数据。"""
    try:
        with db_cursor() as (_, cursor):
            data = {}

            cursor.execute("SELECT dept_code, dept_name FROM sys_dept WHERE dept_status='有效' ORDER BY dept_code")
            data["depts"] = cursor.fetchall()

            cursor.execute("SELECT emp_code, emp_name FROM sys_emp WHERE account_status='启用' ORDER BY emp_code")
            data["emps"] = cursor.fetchall()

            cursor.execute("SELECT supplier_code, supplier_name FROM supplier WHERE coop_status='合作中' ORDER BY supplier_code")
            data["suppliers"] = cursor.fetchall()

            cursor.execute("SELECT type_code, type_name FROM material_type WHERE type_status='有效' ORDER BY type_code")
            data["material_types"] = cursor.fetchall()

            cursor.execute("SELECT material_code, material_name, ref_price, safe_qty FROM material WHERE material_status='有效' ORDER BY material_code")
            data["materials"] = cursor.fetchall()

            cursor.execute("SELECT warehouse_code, warehouse_name FROM warehouse WHERE warehouse_status='启用' ORDER BY warehouse_code")
            data["warehouses"] = cursor.fetchall()

            cursor.execute(
                """
                SELECT location_code, warehouse_code, area_code
                FROM location
                WHERE location_status='可用'
                ORDER BY location_code
                """
            )
            data["locations"] = cursor.fetchall()

            cursor.execute("SELECT apply_no FROM material_apply ORDER BY apply_no DESC LIMIT 100")
            data["apply_nos"] = cursor.fetchall()

            cursor.execute("SELECT po_no, bill_status FROM po_main ORDER BY po_no DESC LIMIT 100")
            data["po_nos"] = cursor.fetchall()

            cursor.execute("SELECT check_no, rel_po_no, check_result FROM check_order ORDER BY check_no DESC LIMIT 100")
            data["check_nos"] = cursor.fetchall()

            return json_ok(data=data)
    except Exception as exc:
        return json_fail(f"读取下拉数据失败：{exc}")


# ---------------------------
# 首页概览接口（含低库存预警）
# ---------------------------
@app.route("/api/dashboard", methods=["GET"])
@login_required
def dashboard_api():
    """首页统计卡片 + 低库存预警 + 财务待审列表。"""
    try:
        with db_cursor() as (_, cursor):
            stats = {}

            cursor.execute("SELECT COUNT(*) AS c FROM material")
            stats["material_count"] = cursor.fetchone()["c"]

            cursor.execute("SELECT COUNT(*) AS c FROM supplier")
            stats["supplier_count"] = cursor.fetchone()["c"]

            cursor.execute("SELECT COUNT(*) AS c FROM po_main")
            stats["po_count"] = cursor.fetchone()["c"]

            cursor.execute("SELECT COUNT(*) AS c FROM in_order_main")
            stats["in_count"] = cursor.fetchone()["c"]

            cursor.execute("SELECT COUNT(*) AS c FROM out_order_main")
            stats["out_count"] = cursor.fetchone()["c"]

            low_stock_sql = """
                SELECT
                    m.material_code,
                    m.material_name,
                    m.safe_qty,
                    IFNULL(s.balance_qty, 0) AS balance_qty
                FROM material m
                LEFT JOIN (
                    SELECT sl.material_code, sl.balance_qty
                    FROM stock_ledger sl
                    INNER JOIN (
                        SELECT material_code, MAX(ledger_id) AS max_id
                        FROM stock_ledger
                        GROUP BY material_code
                    ) t ON sl.ledger_id = t.max_id
                ) s ON m.material_code = s.material_code
                WHERE IFNULL(s.balance_qty, 0) < m.safe_qty
                ORDER BY m.material_code
            """
            cursor.execute(low_stock_sql)
            low_stock_rows = cursor.fetchall()

            pending_sql = """
                SELECT 'material_apply' AS bill_table, '需求申请' AS bill_type, apply_no AS bill_no, bill_status, apply_date AS bill_date
                FROM material_apply WHERE bill_status='待审'
                UNION ALL
                SELECT 'po_main' AS bill_table, '采购订单' AS bill_type, po_no AS bill_no, bill_status, order_date AS bill_date
                FROM po_main WHERE bill_status='待审'
                UNION ALL
                SELECT 'in_order_main' AS bill_table, '入库单' AS bill_type, in_no AS bill_no, bill_status, in_date AS bill_date
                FROM in_order_main WHERE bill_status='待审'
                UNION ALL
                SELECT 'out_order_main' AS bill_table, '出库单' AS bill_type, out_no AS bill_no, bill_status, out_date AS bill_date
                FROM out_order_main WHERE bill_status='待审'
                ORDER BY bill_date DESC
                LIMIT 20
            """
            cursor.execute(pending_sql)
            pending_rows = cursor.fetchall()

            return json_ok(data={"stats": stats, "low_stock": low_stock_rows, "pending_audit": pending_rows})
    except Exception as exc:
        return json_fail(f"读取首页数据失败：{exc}")


# ---------------------------
# 系统管理：部门
# ---------------------------
@app.route("/api/dept", methods=["GET", "POST"])
@login_required
def dept_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT dept_code, dept_name, director_emp_code, dept_phone, dept_status, create_time, remark
                    FROM sys_dept
                    WHERE (%s='' OR dept_code LIKE %s OR dept_name LIKE %s)
                    ORDER BY dept_code
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw))
                rows = cursor.fetchall()
                return json_ok(data=rows)
        except Exception as exc:
            return json_fail(f"查询部门失败：{exc}")

    action = request.form.get("action")
    dept_code = (request.form.get("dept_code") or "").strip()
    dept_name = (request.form.get("dept_name") or "").strip()
    director_emp_code = (request.form.get("director_emp_code") or "").strip() or None
    dept_phone = (request.form.get("dept_phone") or "").strip() or None
    dept_status = (request.form.get("dept_status") or "有效").strip()
    remark = (request.form.get("remark") or "").strip() or None

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                if not dept_code or not dept_name:
                    return json_fail("部门编号和部门名称不能为空")
                sql = """
                    INSERT INTO sys_dept(dept_code, dept_name, director_emp_code, dept_phone, dept_status, remark)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (dept_code, dept_name, director_emp_code, dept_phone, dept_status, remark))

            elif action == "update":
                sql = """
                    UPDATE sys_dept
                    SET dept_name=%s, director_emp_code=%s, dept_phone=%s, dept_status=%s, remark=%s
                    WHERE dept_code=%s
                """
                cursor.execute(sql, (dept_name, director_emp_code, dept_phone, dept_status, remark, dept_code))

            elif action == "delete":
                cursor.execute("DELETE FROM sys_dept WHERE dept_code=%s", (dept_code,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("部门操作成功")
    except Exception as exc:
        return json_fail(f"部门操作失败：{exc}")


# ---------------------------
# 系统管理：员工
# ---------------------------
@app.route("/api/emp", methods=["GET", "POST"])
@login_required
def emp_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT e.emp_code, e.emp_name, e.sex, e.dept_code, d.dept_name, e.post, e.phone,
                           e.entry_date, e.account, e.account_status, e.remark
                    FROM sys_emp e
                    LEFT JOIN sys_dept d ON e.dept_code=d.dept_code
                    WHERE (%s='' OR e.emp_code LIKE %s OR e.emp_name LIKE %s OR e.account LIKE %s)
                    ORDER BY e.emp_code
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw, like_kw))
                rows = cursor.fetchall()
                return json_ok(data=rows)
        except Exception as exc:
            return json_fail(f"查询员工失败：{exc}")

    action = request.form.get("action")
    emp_code = (request.form.get("emp_code") or "").strip()
    emp_name = (request.form.get("emp_name") or "").strip()
    sex = (request.form.get("sex") or "").strip() or None
    dept_code = (request.form.get("dept_code") or "").strip()
    post = (request.form.get("post") or "").strip() or None
    phone = (request.form.get("phone") or "").strip() or None
    entry_date = (request.form.get("entry_date") or "").strip() or None
    account = (request.form.get("account") or "").strip()
    password = request.form.get("password") or ""
    account_status = (request.form.get("account_status") or "启用").strip()
    remark = (request.form.get("remark") or "").strip() or None

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                if not all([emp_code, emp_name, dept_code, account, password]):
                    return json_fail("工号、姓名、部门、账号、密码不能为空")
                sql = """
                    INSERT INTO sys_emp(
                        emp_code, emp_name, sex, dept_code, post, phone, entry_date,
                        account, password, account_status, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(
                    sql,
                    (
                        emp_code,
                        emp_name,
                        sex,
                        dept_code,
                        post,
                        phone,
                        entry_date,
                        account,
                        md5_text(password),
                        account_status,
                        remark,
                    ),
                )

            elif action == "update":
                if password:
                    sql = """
                        UPDATE sys_emp
                        SET emp_name=%s, sex=%s, dept_code=%s, post=%s, phone=%s,
                            entry_date=%s, account=%s, password=%s, account_status=%s, remark=%s
                        WHERE emp_code=%s
                    """
                    cursor.execute(
                        sql,
                        (
                            emp_name,
                            sex,
                            dept_code,
                            post,
                            phone,
                            entry_date,
                            account,
                            md5_text(password),
                            account_status,
                            remark,
                            emp_code,
                        ),
                    )
                else:
                    sql = """
                        UPDATE sys_emp
                        SET emp_name=%s, sex=%s, dept_code=%s, post=%s, phone=%s,
                            entry_date=%s, account=%s, account_status=%s, remark=%s
                        WHERE emp_code=%s
                    """
                    cursor.execute(
                        sql,
                        (emp_name, sex, dept_code, post, phone, entry_date, account, account_status, remark, emp_code),
                    )

            elif action == "delete":
                cursor.execute("DELETE FROM sys_emp WHERE emp_code=%s", (emp_code,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("员工操作成功")
    except Exception as exc:
        return json_fail(f"员工操作失败：{exc}")


# ---------------------------
# 基础数据：物料分类
# ---------------------------
@app.route("/api/material_type", methods=["GET", "POST"])
@login_required
def material_type_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT type_code, type_name, parent_type_code, type_level, type_status, remark
                    FROM material_type
                    WHERE (%s='' OR type_code LIKE %s OR type_name LIKE %s)
                    ORDER BY type_code
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询物料分类失败：{exc}")

    action = request.form.get("action")
    type_code = (request.form.get("type_code") or "").strip()
    type_name = (request.form.get("type_name") or "").strip()
    parent_type_code = (request.form.get("parent_type_code") or "").strip() or None
    type_level = (request.form.get("type_level") or "1").strip()
    type_status = (request.form.get("type_status") or "有效").strip()
    remark = (request.form.get("remark") or "").strip() or None

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                sql = """
                    INSERT INTO material_type(type_code, type_name, parent_type_code, type_level, type_status, remark)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (type_code, type_name, parent_type_code, type_level, type_status, remark))
            elif action == "update":
                sql = """
                    UPDATE material_type
                    SET type_name=%s, parent_type_code=%s, type_level=%s, type_status=%s, remark=%s
                    WHERE type_code=%s
                """
                cursor.execute(sql, (type_name, parent_type_code, type_level, type_status, remark, type_code))
            elif action == "delete":
                cursor.execute("DELETE FROM material_type WHERE type_code=%s", (type_code,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("物料分类操作成功")
    except Exception as exc:
        return json_fail(f"物料分类操作失败：{exc}")


# ---------------------------
# 基础数据：供应商
# ---------------------------
@app.route("/api/supplier", methods=["GET", "POST"])
@login_required
def supplier_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT supplier_code, supplier_name, credit_code, address, contact, phone,
                           bank_account, supplier_level, coop_status, entry_date, remark
                    FROM supplier
                    WHERE (%s='' OR supplier_code LIKE %s OR supplier_name LIKE %s)
                    ORDER BY supplier_code
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询供应商失败：{exc}")

    action = request.form.get("action")
    supplier_code = (request.form.get("supplier_code") or "").strip()
    supplier_name = (request.form.get("supplier_name") or "").strip()
    credit_code = (request.form.get("credit_code") or "").strip() or None
    address = (request.form.get("address") or "").strip() or None
    contact = (request.form.get("contact") or "").strip()
    phone = (request.form.get("phone") or "").strip()
    bank_account = (request.form.get("bank_account") or "").strip() or None
    supplier_level = (request.form.get("supplier_level") or "B").strip()
    coop_status = (request.form.get("coop_status") or "合作中").strip()
    entry_date = (request.form.get("entry_date") or "").strip() or None
    remark = (request.form.get("remark") or "").strip() or None

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                sql = """
                    INSERT INTO supplier(
                        supplier_code, supplier_name, credit_code, address, contact, phone,
                        bank_account, supplier_level, coop_status, entry_date, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(
                    sql,
                    (
                        supplier_code,
                        supplier_name,
                        credit_code,
                        address,
                        contact,
                        phone,
                        bank_account,
                        supplier_level,
                        coop_status,
                        entry_date,
                        remark,
                    ),
                )
            elif action == "update":
                sql = """
                    UPDATE supplier
                    SET supplier_name=%s, credit_code=%s, address=%s, contact=%s, phone=%s,
                        bank_account=%s, supplier_level=%s, coop_status=%s, entry_date=%s, remark=%s
                    WHERE supplier_code=%s
                """
                cursor.execute(
                    sql,
                    (
                        supplier_name,
                        credit_code,
                        address,
                        contact,
                        phone,
                        bank_account,
                        supplier_level,
                        coop_status,
                        entry_date,
                        remark,
                        supplier_code,
                    ),
                )
            elif action == "delete":
                cursor.execute("DELETE FROM supplier WHERE supplier_code=%s", (supplier_code,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("供应商操作成功")
    except Exception as exc:
        return json_fail(f"供应商操作失败：{exc}")


# ---------------------------
# 基础数据：物料
# ---------------------------
@app.route("/api/material", methods=["GET", "POST"])
@login_required
def material_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT m.material_code, m.material_name, m.spec, m.type_code, mt.type_name,
                           m.unit, m.safe_qty, m.max_qty, m.min_qty, m.main_supplier_code,
                           s.supplier_name, m.ref_price, m.material_status, m.create_time, m.remark
                    FROM material m
                    LEFT JOIN material_type mt ON m.type_code=mt.type_code
                    LEFT JOIN supplier s ON m.main_supplier_code=s.supplier_code
                    WHERE (%s='' OR m.material_code LIKE %s OR m.material_name LIKE %s)
                    ORDER BY m.material_code
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询物料失败：{exc}")

    action = request.form.get("action")
    material_code = (request.form.get("material_code") or "").strip()
    material_name = (request.form.get("material_name") or "").strip()
    spec = (request.form.get("spec") or "").strip() or None
    type_code = (request.form.get("type_code") or "").strip()
    unit = (request.form.get("unit") or "").strip()
    safe_qty = request.form.get("safe_qty") or 0
    max_qty = request.form.get("max_qty") or 0
    min_qty = request.form.get("min_qty") or 0
    main_supplier_code = (request.form.get("main_supplier_code") or "").strip() or None
    ref_price = request.form.get("ref_price") or 0
    material_status = (request.form.get("material_status") or "有效").strip()
    remark = (request.form.get("remark") or "").strip() or None

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                sql = """
                    INSERT INTO material(
                        material_code, material_name, spec, type_code, unit,
                        safe_qty, max_qty, min_qty, main_supplier_code,
                        ref_price, material_status, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(
                    sql,
                    (
                        material_code,
                        material_name,
                        spec,
                        type_code,
                        unit,
                        safe_qty,
                        max_qty,
                        min_qty,
                        main_supplier_code,
                        ref_price,
                        material_status,
                        remark,
                    ),
                )
            elif action == "update":
                sql = """
                    UPDATE material
                    SET material_name=%s, spec=%s, type_code=%s, unit=%s,
                        safe_qty=%s, max_qty=%s, min_qty=%s, main_supplier_code=%s,
                        ref_price=%s, material_status=%s, remark=%s
                    WHERE material_code=%s
                """
                cursor.execute(
                    sql,
                    (
                        material_name,
                        spec,
                        type_code,
                        unit,
                        safe_qty,
                        max_qty,
                        min_qty,
                        main_supplier_code,
                        ref_price,
                        material_status,
                        remark,
                        material_code,
                    ),
                )
            elif action == "delete":
                cursor.execute("DELETE FROM material WHERE material_code=%s", (material_code,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("物料操作成功")
    except Exception as exc:
        return json_fail(f"物料操作失败：{exc}")


# ---------------------------
# 基础数据：仓库与库位
# ---------------------------
@app.route("/api/warehouse", methods=["GET", "POST"])
@login_required
def warehouse_api():
    entity = (request.values.get("entity") or "warehouse").strip()

    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                if entity == "location":
                    sql = """
                        SELECT l.location_code, l.warehouse_code, w.warehouse_name,
                               l.area_code, l.location_type, l.location_status, l.remark
                        FROM location l
                        LEFT JOIN warehouse w ON l.warehouse_code=w.warehouse_code
                        WHERE (%s='' OR l.location_code LIKE %s OR l.warehouse_code LIKE %s)
                        ORDER BY l.location_code
                    """
                    like_kw = f"%{keyword}%"
                    cursor.execute(sql, (keyword, like_kw, like_kw))
                    return json_ok(data=cursor.fetchall())

                sql = """
                    SELECT warehouse_code, warehouse_name, address, director_emp_code,
                           warehouse_type, warehouse_status, remark
                    FROM warehouse
                    WHERE (%s='' OR warehouse_code LIKE %s OR warehouse_name LIKE %s)
                    ORDER BY warehouse_code
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询仓库/库位失败：{exc}")

    action = request.form.get("action")

    try:
        with db_cursor() as (conn, cursor):
            if entity == "location":
                location_code = (request.form.get("location_code") or "").strip()
                warehouse_code = (request.form.get("warehouse_code") or "").strip()
                area_code = (request.form.get("area_code") or "").strip() or None
                location_type = (request.form.get("location_type") or "").strip() or None
                location_status = (request.form.get("location_status") or "可用").strip()
                remark = (request.form.get("remark") or "").strip() or None

                if action == "add":
                    sql = """
                        INSERT INTO location(location_code, warehouse_code, area_code, location_type, location_status, remark)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """
                    cursor.execute(sql, (location_code, warehouse_code, area_code, location_type, location_status, remark))
                elif action == "update":
                    sql = """
                        UPDATE location
                        SET warehouse_code=%s, area_code=%s, location_type=%s, location_status=%s, remark=%s
                        WHERE location_code=%s
                    """
                    cursor.execute(sql, (warehouse_code, area_code, location_type, location_status, remark, location_code))
                elif action == "delete":
                    cursor.execute("DELETE FROM location WHERE location_code=%s", (location_code,))
                else:
                    return json_fail("不支持的操作类型")

                conn.commit()
                return json_ok("库位操作成功")

            warehouse_code = (request.form.get("warehouse_code") or "").strip()
            warehouse_name = (request.form.get("warehouse_name") or "").strip()
            address = (request.form.get("address") or "").strip() or None
            director_emp_code = (request.form.get("director_emp_code") or "").strip() or None
            warehouse_type = (request.form.get("warehouse_type") or "").strip() or None
            warehouse_status = (request.form.get("warehouse_status") or "启用").strip()
            remark = (request.form.get("remark") or "").strip() or None

            if action == "add":
                sql = """
                    INSERT INTO warehouse(
                        warehouse_code, warehouse_name, address, director_emp_code,
                        warehouse_type, warehouse_status, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(
                    sql,
                    (
                        warehouse_code,
                        warehouse_name,
                        address,
                        director_emp_code,
                        warehouse_type,
                        warehouse_status,
                        remark,
                    ),
                )
            elif action == "update":
                sql = """
                    UPDATE warehouse
                    SET warehouse_name=%s, address=%s, director_emp_code=%s,
                        warehouse_type=%s, warehouse_status=%s, remark=%s
                    WHERE warehouse_code=%s
                """
                cursor.execute(
                    sql,
                    (
                        warehouse_name,
                        address,
                        director_emp_code,
                        warehouse_type,
                        warehouse_status,
                        remark,
                        warehouse_code,
                    ),
                )
            elif action == "delete":
                cursor.execute("DELETE FROM warehouse WHERE warehouse_code=%s", (warehouse_code,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("仓库操作成功")
    except Exception as exc:
        return json_fail(f"仓库/库位操作失败：{exc}")


# ---------------------------
# 采购管理：需求申请
# ---------------------------
@app.route("/api/material_apply", methods=["GET", "POST"])
@login_required
def material_apply_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT a.apply_no, a.dept_code, d.dept_name, a.emp_code, e.emp_name,
                           a.apply_date, a.total_qty, a.bill_status,
                           a.audit_emp_code, ae.emp_name AS audit_emp_name,
                           a.audit_date, a.audit_remark, a.remark
                    FROM material_apply a
                    LEFT JOIN sys_dept d ON a.dept_code=d.dept_code
                    LEFT JOIN sys_emp e ON a.emp_code=e.emp_code
                    LEFT JOIN sys_emp ae ON a.audit_emp_code=ae.emp_code
                    WHERE (%s='' OR a.apply_no LIKE %s)
                    ORDER BY a.apply_no DESC
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询需求申请失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                apply_no = (request.form.get("apply_no") or "").strip()
                dept_code = (request.form.get("dept_code") or session.get("dept_code") or "").strip()
                emp_code = (request.form.get("emp_code") or session.get("emp_code") or "").strip()
                total_qty = request.form.get("total_qty") or 0
                remark = (request.form.get("remark") or "").strip() or None

                if not apply_no:
                    apply_no = generate_bill_no(cursor, "SQ", "material_apply", "apply_no")

                sql = """
                    INSERT INTO material_apply(
                        apply_no, dept_code, emp_code, apply_date,
                        total_qty, bill_status, remark
                    ) VALUES (%s, %s, %s, NOW(), %s, '草稿', %s)
                """
                cursor.execute(sql, (apply_no, dept_code, emp_code, total_qty, remark))

            elif action == "update":
                apply_no = (request.form.get("apply_no") or "").strip()
                total_qty = request.form.get("total_qty") or 0
                bill_status = (request.form.get("bill_status") or "草稿").strip()
                remark = (request.form.get("remark") or "").strip() or None

                sql = """
                    UPDATE material_apply
                    SET total_qty=%s, bill_status=%s, remark=%s
                    WHERE apply_no=%s
                """
                cursor.execute(sql, (total_qty, bill_status, remark, apply_no))

            elif action == "delete":
                apply_no = (request.form.get("apply_no") or "").strip()
                cursor.execute("DELETE FROM material_apply WHERE apply_no=%s", (apply_no,))

            elif action == "audit":
                apply_no = (request.form.get("apply_no") or "").strip()
                result = (request.form.get("result") or "通过").strip()
                audit_remark = (request.form.get("audit_remark") or "").strip() or None

                if result == "通过":
                    status = "已审"
                else:
                    status = "驳回"

                sql = """
                    UPDATE material_apply
                    SET bill_status=%s, audit_emp_code=%s, audit_date=NOW(), audit_remark=%s
                    WHERE apply_no=%s
                """
                cursor.execute(sql, (status, session.get("emp_code"), audit_remark, apply_no))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("需求申请操作成功")
    except Exception as exc:
        return json_fail(f"需求申请操作失败：{exc}")


# ---------------------------
# 采购管理：采购订单主表
# ---------------------------
@app.route("/api/po", methods=["GET", "POST"])
@login_required
def po_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT p.po_no, p.supplier_code, s.supplier_name, p.order_date,
                           p.require_arrive_date, p.total_amount, p.create_emp_code,
                           ce.emp_name AS create_emp_name, p.create_dept_code, d.dept_name,
                           p.audit_emp_code, ae.emp_name AS audit_emp_name,
                           p.audit_date, p.bill_status, p.payment_term, p.remark
                    FROM po_main p
                    LEFT JOIN supplier s ON p.supplier_code=s.supplier_code
                    LEFT JOIN sys_emp ce ON p.create_emp_code=ce.emp_code
                    LEFT JOIN sys_emp ae ON p.audit_emp_code=ae.emp_code
                    LEFT JOIN sys_dept d ON p.create_dept_code=d.dept_code
                    WHERE (%s='' OR p.po_no LIKE %s)
                    ORDER BY p.po_no DESC
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询采购订单失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                po_no = (request.form.get("po_no") or "").strip()
                supplier_code = (request.form.get("supplier_code") or "").strip()
                require_arrive_date = (request.form.get("require_arrive_date") or "").strip() or None
                payment_term = (request.form.get("payment_term") or "").strip() or None
                remark = (request.form.get("remark") or "").strip() or None

                if not po_no:
                    po_no = generate_bill_no(cursor, "CG", "po_main", "po_no")

                sql = """
                    INSERT INTO po_main(
                        po_no, supplier_code, order_date, require_arrive_date,
                        total_amount, create_emp_code, create_dept_code,
                        bill_status, payment_term, remark
                    ) VALUES (%s, %s, NOW(), %s, 0, %s, %s, '草稿', %s, %s)
                """
                cursor.execute(
                    sql,
                    (
                        po_no,
                        supplier_code,
                        require_arrive_date,
                        session.get("emp_code"),
                        session.get("dept_code"),
                        payment_term,
                        remark,
                    ),
                )
                conn.commit()
                return json_ok("采购订单新增成功", {"po_no": po_no})

            if action == "update":
                po_no = (request.form.get("po_no") or "").strip()
                supplier_code = (request.form.get("supplier_code") or "").strip()
                require_arrive_date = (request.form.get("require_arrive_date") or "").strip() or None
                payment_term = (request.form.get("payment_term") or "").strip() or None
                bill_status = (request.form.get("bill_status") or "草稿").strip()
                remark = (request.form.get("remark") or "").strip() or None

                sql = """
                    UPDATE po_main
                    SET supplier_code=%s, require_arrive_date=%s,
                        payment_term=%s, bill_status=%s, remark=%s
                    WHERE po_no=%s
                """
                cursor.execute(sql, (supplier_code, require_arrive_date, payment_term, bill_status, remark, po_no))

            elif action == "delete":
                po_no = (request.form.get("po_no") or "").strip()
                cursor.execute("DELETE FROM po_main WHERE po_no=%s", (po_no,))

            elif action == "audit":
                po_no = (request.form.get("po_no") or "").strip()
                result = (request.form.get("result") or "通过").strip()

                status = "已审" if result == "通过" else "驳回"
                sql = """
                    UPDATE po_main
                    SET bill_status=%s, audit_emp_code=%s, audit_date=NOW()
                    WHERE po_no=%s
                """
                cursor.execute(sql, (status, session.get("emp_code"), po_no))

            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("采购订单操作成功")
    except Exception as exc:
        return json_fail(f"采购订单操作失败：{exc}")


# ---------------------------
# 采购管理：采购订单明细
# ---------------------------
@app.route("/api/po_detail", methods=["GET", "POST"])
@login_required
def po_detail_api():
    if request.method == "GET":
        po_no = (request.args.get("po_no") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT d.detail_id, d.po_no, d.material_code, m.material_name,
                           d.order_qty, d.price, d.amount, d.arrive_qty, d.un_arrive_qty, d.remark
                    FROM po_detail d
                    LEFT JOIN material m ON d.material_code=m.material_code
                    WHERE d.po_no=%s
                    ORDER BY d.detail_id
                """
                cursor.execute(sql, (po_no,))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询采购明细失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                po_no = (request.form.get("po_no") or "").strip()
                material_code = (request.form.get("material_code") or "").strip()
                order_qty = float(request.form.get("order_qty") or 0)
                price = float(request.form.get("price") or 0)
                amount = round(order_qty * price, 2)
                remark = (request.form.get("remark") or "").strip() or None

                sql = """
                    INSERT INTO po_detail(
                        po_no, material_code, order_qty, price, amount,
                        arrive_qty, un_arrive_qty, remark
                    ) VALUES (%s, %s, %s, %s, %s, 0, %s, %s)
                """
                cursor.execute(sql, (po_no, material_code, order_qty, price, amount, order_qty, remark))

                recalc_total(cursor, "po_detail", "po_main", "po_no", "total_amount", po_no, "amount")

            elif action == "delete":
                detail_id = request.form.get("detail_id")
                po_no = (request.form.get("po_no") or "").strip()
                cursor.execute("DELETE FROM po_detail WHERE detail_id=%s", (detail_id,))
                recalc_total(cursor, "po_detail", "po_main", "po_no", "total_amount", po_no, "amount")
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("采购明细操作成功")
    except Exception as exc:
        return json_fail(f"采购明细操作失败：{exc}")


# ---------------------------
# 质检管理：质检单
# ---------------------------
@app.route("/api/check_order", methods=["GET", "POST"])
@login_required
def check_order_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT c.check_no, c.rel_po_no, p.bill_status AS po_status,
                           c.arrive_date, c.check_date, c.create_emp_code,
                           ce.emp_name AS create_emp_name, c.check_emp_code,
                           qe.emp_name AS check_emp_name, c.audit_emp_code,
                           ae.emp_name AS audit_emp_name, c.bill_status, c.check_result, c.remark
                    FROM check_order c
                    LEFT JOIN po_main p ON c.rel_po_no=p.po_no
                    LEFT JOIN sys_emp ce ON c.create_emp_code=ce.emp_code
                    LEFT JOIN sys_emp qe ON c.check_emp_code=qe.emp_code
                    LEFT JOIN sys_emp ae ON c.audit_emp_code=ae.emp_code
                    WHERE (%s='' OR c.check_no LIKE %s OR c.rel_po_no LIKE %s)
                    ORDER BY c.check_no DESC
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询质检单失败：{exc}")

    action = request.form.get("action")

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                rel_po_no = (request.form.get("rel_po_no") or "").strip()
                arrive_date = (request.form.get("arrive_date") or "").strip() or None
                check_emp_code = (request.form.get("check_emp_code") or session.get("emp_code") or "").strip()
                remark = (request.form.get("remark") or "").strip() or None

                cursor.execute("SELECT bill_status FROM po_main WHERE po_no=%s", (rel_po_no,))
                po_row = cursor.fetchone()
                if not po_row:
                    return json_fail("关联采购单不存在")
                if po_row["bill_status"] != "已审":
                    return json_fail("采购订单未审核，不能创建质检单")

                check_no = generate_bill_no(cursor, "ZJ", "check_order", "check_no")
                sql = """
                    INSERT INTO check_order(
                        check_no, rel_po_no, arrive_date, check_date,
                        create_emp_code, check_emp_code, bill_status, remark
                    ) VALUES (%s, %s, %s, NOW(), %s, %s, '待检', %s)
                """
                cursor.execute(
                    sql,
                    (check_no, rel_po_no, arrive_date, session.get("emp_code"), check_emp_code, remark),
                )
                conn.commit()
                return json_ok("质检单创建成功", {"check_no": check_no})

            if action == "finish":
                check_no = (request.form.get("check_no") or "").strip()
                check_result = (request.form.get("check_result") or "合格").strip()
                remark = (request.form.get("remark") or "").strip() or None
                sql = """
                    UPDATE check_order
                    SET check_result=%s, bill_status='已完成', audit_emp_code=%s, remark=%s
                    WHERE check_no=%s
                """
                cursor.execute(sql, (check_result, session.get("emp_code"), remark, check_no))

            elif action == "delete":
                check_no = (request.form.get("check_no") or "").strip()
                cursor.execute("DELETE FROM check_order WHERE check_no=%s", (check_no,))
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("质检单操作成功")
    except Exception as exc:
        return json_fail(f"质检单操作失败：{exc}")


# ---------------------------
# 库存管理：入库单主表
# ---------------------------
@app.route("/api/in_order", methods=["GET", "POST"])
@login_required
def in_order_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT i.in_no, i.rel_po_no, i.rel_check_no, i.supplier_code, s.supplier_name,
                           i.in_date, i.warehouse_code, w.warehouse_name, i.total_qty,
                           i.create_emp_code, ce.emp_name AS create_emp_name,
                           i.audit_emp_code, ae.emp_name AS audit_emp_name,
                           i.audit_date, i.bill_status, i.remark
                    FROM in_order_main i
                    LEFT JOIN supplier s ON i.supplier_code=s.supplier_code
                    LEFT JOIN warehouse w ON i.warehouse_code=w.warehouse_code
                    LEFT JOIN sys_emp ce ON i.create_emp_code=ce.emp_code
                    LEFT JOIN sys_emp ae ON i.audit_emp_code=ae.emp_code
                    WHERE (%s='' OR i.in_no LIKE %s)
                    ORDER BY i.in_no DESC
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询入库单失败：{exc}")

    action = request.form.get("action")

    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                rel_po_no = (request.form.get("rel_po_no") or "").strip()
                rel_check_no = (request.form.get("rel_check_no") or "").strip()
                supplier_code = (request.form.get("supplier_code") or "").strip()
                warehouse_code = (request.form.get("warehouse_code") or "").strip()
                remark = (request.form.get("remark") or "").strip() or None

                cursor.execute("SELECT bill_status FROM po_main WHERE po_no=%s", (rel_po_no,))
                po_row = cursor.fetchone()
                if not po_row:
                    return json_fail("关联采购单不存在")
                if po_row["bill_status"] != "已审":
                    return json_fail("采购订单未审核，不能创建入库单")

                cursor.execute("SELECT check_result FROM check_order WHERE check_no=%s", (rel_check_no,))
                check_row = cursor.fetchone()
                if not check_row:
                    return json_fail("关联质检单不存在")

                in_no = generate_bill_no(cursor, "RK", "in_order_main", "in_no")
                sql = """
                    INSERT INTO in_order_main(
                        in_no, rel_po_no, rel_check_no, supplier_code,
                        in_date, warehouse_code, total_qty, create_emp_code,
                        bill_status, remark
                    ) VALUES (%s, %s, %s, %s, NOW(), %s, 0, %s, '草稿', %s)
                """
                cursor.execute(sql, (in_no, rel_po_no, rel_check_no, supplier_code, warehouse_code, session.get("emp_code"), remark))
                conn.commit()
                return json_ok("入库单创建成功", {"in_no": in_no})

            if action == "delete":
                in_no = (request.form.get("in_no") or "").strip()
                cursor.execute("DELETE FROM in_order_main WHERE in_no=%s", (in_no,))

            elif action == "audit":
                in_no = (request.form.get("in_no") or "").strip()

                cursor.execute("SELECT * FROM in_order_main WHERE in_no=%s", (in_no,))
                in_main = cursor.fetchone()
                if not in_main:
                    return json_fail("入库单不存在")

                if in_main["bill_status"] == "已审":
                    return json_fail("入库单已审核，不能重复审核")

                cursor.execute("SELECT check_result FROM check_order WHERE check_no=%s", (in_main["rel_check_no"],))
                check_row = cursor.fetchone()
                if not check_row or check_row["check_result"] != "合格":
                    return json_fail("质检结果非合格，禁止入库审核")

                cursor.execute(
                    """
                    SELECT material_code, in_qty, location_code, unit_price
                    FROM in_order_detail
                    WHERE in_no=%s
                    """,
                    (in_no,),
                )
                details = cursor.fetchall()
                if not details:
                    return json_fail("入库单没有明细，不能审核")

                # 审核入库：写库存台账（入数量）
                for row in details:
                    append_stock_ledger(
                        cursor=cursor,
                        material_code=row["material_code"],
                        warehouse_code=in_main["warehouse_code"],
                        location_code=row["location_code"],
                        in_qty=float(row["in_qty"]),
                        out_qty=0,
                        rel_bill_no=in_no,
                        rel_bill_type="采购入库",
                        remark="入库单审核自动记账",
                    )

                cursor.execute(
                    """
                    UPDATE in_order_main
                    SET bill_status='已审', audit_emp_code=%s, audit_date=NOW()
                    WHERE in_no=%s
                    """,
                    (session.get("emp_code"), in_no),
                )

            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("入库单操作成功")
    except Exception as exc:
        return json_fail(f"入库单操作失败：{exc}")


# ---------------------------
# 库存管理：入库明细
# ---------------------------
@app.route("/api/in_order_detail", methods=["GET", "POST"])
@login_required
def in_order_detail_api():
    if request.method == "GET":
        in_no = (request.args.get("in_no") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT d.detail_id, d.in_no, d.material_code, m.material_name,
                           d.in_qty, d.location_code, d.unit_price, d.total_price, d.remark
                    FROM in_order_detail d
                    LEFT JOIN material m ON d.material_code=m.material_code
                    WHERE d.in_no=%s
                    ORDER BY d.detail_id
                """
                cursor.execute(sql, (in_no,))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询入库明细失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                in_no = (request.form.get("in_no") or "").strip()
                material_code = (request.form.get("material_code") or "").strip()
                in_qty = float(request.form.get("in_qty") or 0)
                location_code = (request.form.get("location_code") or "").strip()
                unit_price = float(request.form.get("unit_price") or 0)
                total_price = round(in_qty * unit_price, 2)
                remark = (request.form.get("remark") or "").strip() or None

                sql = """
                    INSERT INTO in_order_detail(
                        in_no, material_code, in_qty, location_code, unit_price, total_price, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (in_no, material_code, in_qty, location_code, unit_price, total_price, remark))

                recalc_total(cursor, "in_order_detail", "in_order_main", "in_no", "total_qty", in_no, "in_qty")

            elif action == "delete":
                detail_id = request.form.get("detail_id")
                in_no = (request.form.get("in_no") or "").strip()
                cursor.execute("DELETE FROM in_order_detail WHERE detail_id=%s", (detail_id,))
                recalc_total(cursor, "in_order_detail", "in_order_main", "in_no", "total_qty", in_no, "in_qty")
            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("入库明细操作成功")
    except Exception as exc:
        return json_fail(f"入库明细操作失败：{exc}")


# ---------------------------
# 库存管理：出库主表
# ---------------------------
@app.route("/api/out_order", methods=["GET", "POST"])
@login_required
def out_order_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT o.out_no, o.rel_apply_no, o.dept_code, d.dept_name,
                           o.out_date, o.warehouse_code, w.warehouse_name,
                           o.total_qty, o.create_emp_code, ce.emp_name AS create_emp_name,
                           o.audit_emp_code, ae.emp_name AS audit_emp_name,
                           o.audit_date, o.bill_status, o.out_type, o.remark
                    FROM out_order_main o
                    LEFT JOIN sys_dept d ON o.dept_code=d.dept_code
                    LEFT JOIN warehouse w ON o.warehouse_code=w.warehouse_code
                    LEFT JOIN sys_emp ce ON o.create_emp_code=ce.emp_code
                    LEFT JOIN sys_emp ae ON o.audit_emp_code=ae.emp_code
                    WHERE (%s='' OR o.out_no LIKE %s)
                    ORDER BY o.out_no DESC
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询出库单失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                rel_apply_no = (request.form.get("rel_apply_no") or "").strip() or None
                dept_code = (request.form.get("dept_code") or session.get("dept_code") or "").strip()
                warehouse_code = (request.form.get("warehouse_code") or "").strip()
                out_type = (request.form.get("out_type") or "生产领料").strip()
                remark = (request.form.get("remark") or "").strip() or None

                out_no = generate_bill_no(cursor, "CK", "out_order_main", "out_no")
                sql = """
                    INSERT INTO out_order_main(
                        out_no, rel_apply_no, dept_code, out_date,
                        warehouse_code, total_qty, create_emp_code,
                        bill_status, out_type, remark
                    ) VALUES (%s, %s, %s, NOW(), %s, 0, %s, '草稿', %s, %s)
                """
                cursor.execute(sql, (out_no, rel_apply_no, dept_code, warehouse_code, session.get("emp_code"), out_type, remark))
                conn.commit()
                return json_ok("出库单创建成功", {"out_no": out_no})

            if action == "delete":
                out_no = (request.form.get("out_no") or "").strip()
                cursor.execute("DELETE FROM out_order_main WHERE out_no=%s", (out_no,))

            elif action == "audit":
                out_no = (request.form.get("out_no") or "").strip()

                cursor.execute("SELECT * FROM out_order_main WHERE out_no=%s", (out_no,))
                out_main = cursor.fetchone()
                if not out_main:
                    return json_fail("出库单不存在")

                if out_main["bill_status"] == "已审":
                    return json_fail("出库单已审核，不能重复审核")

                cursor.execute(
                    """
                    SELECT material_code, out_qty, location_code
                    FROM out_order_detail
                    WHERE out_no=%s
                    """,
                    (out_no,),
                )
                details = cursor.fetchall()
                if not details:
                    return json_fail("出库单没有明细，不能审核")

                # 审核前先做库存校验：任一明细不足都禁止审核
                shortage_rows = []
                for row in details:
                    current_balance = get_current_balance(
                        cursor,
                        row["material_code"],
                        out_main["warehouse_code"],
                        row["location_code"],
                    )
                    need_qty = float(row["out_qty"])
                    if current_balance < need_qty:
                        shortage_rows.append(
                            {
                                "material_code": row["material_code"],
                                "location_code": row["location_code"],
                                "need_qty": need_qty,
                                "current_balance": current_balance,
                            }
                        )

                if shortage_rows:
                    return json_fail("库存不足，禁止审核出库单", shortage_rows)

                # 校验通过后写台账（出数量）
                for row in details:
                    append_stock_ledger(
                        cursor=cursor,
                        material_code=row["material_code"],
                        warehouse_code=out_main["warehouse_code"],
                        location_code=row["location_code"],
                        in_qty=0,
                        out_qty=float(row["out_qty"]),
                        rel_bill_no=out_no,
                        rel_bill_type="生产出库",
                        remark="出库单审核自动记账",
                    )

                cursor.execute(
                    """
                    UPDATE out_order_main
                    SET bill_status='已审', audit_emp_code=%s, audit_date=NOW()
                    WHERE out_no=%s
                    """,
                    (session.get("emp_code"), out_no),
                )

            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("出库单操作成功")
    except Exception as exc:
        return json_fail(f"出库单操作失败：{exc}")


# ---------------------------
# 库存管理：出库明细
# ---------------------------
@app.route("/api/out_order_detail", methods=["GET", "POST"])
@login_required
def out_order_detail_api():
    if request.method == "GET":
        out_no = (request.args.get("out_no") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT d.detail_id, d.out_no, d.material_code, m.material_name,
                           d.out_qty, d.location_code, d.unit_price, d.total_price, d.remark
                    FROM out_order_detail d
                    LEFT JOIN material m ON d.material_code=m.material_code
                    WHERE d.out_no=%s
                    ORDER BY d.detail_id
                """
                cursor.execute(sql, (out_no,))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询出库明细失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                out_no = (request.form.get("out_no") or "").strip()
                material_code = (request.form.get("material_code") or "").strip()
                out_qty = float(request.form.get("out_qty") or 0)
                location_code = (request.form.get("location_code") or "").strip()
                unit_price = float(request.form.get("unit_price") or 0)
                total_price = round(out_qty * unit_price, 2)
                remark = (request.form.get("remark") or "").strip() or None

                sql = """
                    INSERT INTO out_order_detail(
                        out_no, material_code, out_qty, location_code, unit_price, total_price, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (out_no, material_code, out_qty, location_code, unit_price, total_price, remark))

                recalc_total(cursor, "out_order_detail", "out_order_main", "out_no", "total_qty", out_no, "out_qty")

            elif action == "delete":
                detail_id = request.form.get("detail_id")
                out_no = (request.form.get("out_no") or "").strip()
                cursor.execute("DELETE FROM out_order_detail WHERE detail_id=%s", (detail_id,))
                recalc_total(cursor, "out_order_detail", "out_order_main", "out_no", "total_qty", out_no, "out_qty")

            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("出库明细操作成功")
    except Exception as exc:
        return json_fail(f"出库明细操作失败：{exc}")


# ---------------------------
# 库存台账查询
# ---------------------------
@app.route("/api/stock_ledger", methods=["GET"])
@login_required
def stock_ledger_api():
    keyword = (request.args.get("keyword") or "").strip()
    try:
        with db_cursor() as (_, cursor):
            sql = """
                SELECT l.ledger_id, l.material_code, m.material_name,
                       l.warehouse_code, w.warehouse_name, l.location_code,
                       l.in_qty, l.out_qty, l.balance_qty,
                       l.occur_date, l.rel_bill_no, l.rel_bill_type, l.remark
                FROM stock_ledger l
                LEFT JOIN material m ON l.material_code=m.material_code
                LEFT JOIN warehouse w ON l.warehouse_code=w.warehouse_code
                WHERE (%s='' OR l.material_code LIKE %s OR m.material_name LIKE %s OR l.rel_bill_no LIKE %s)
                ORDER BY l.ledger_id DESC
                LIMIT 1000
            """
            like_kw = f"%{keyword}%"
            cursor.execute(sql, (keyword, like_kw, like_kw, like_kw))
            return json_ok(data=cursor.fetchall())
    except Exception as exc:
        return json_fail(f"查询库存台账失败：{exc}")


# ---------------------------
# 库存盘点主表
# ---------------------------
@app.route("/api/stock_check", methods=["GET", "POST"])
@login_required
def stock_check_api():
    if request.method == "GET":
        keyword = (request.args.get("keyword") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT s.check_no, s.warehouse_code, w.warehouse_name, s.check_date,
                           s.check_type, s.create_emp_code, ce.emp_name AS create_emp_name,
                           s.audit_emp_code, ae.emp_name AS audit_emp_name,
                           s.audit_date, s.bill_status, s.remark
                    FROM stock_check_main s
                    LEFT JOIN warehouse w ON s.warehouse_code=w.warehouse_code
                    LEFT JOIN sys_emp ce ON s.create_emp_code=ce.emp_code
                    LEFT JOIN sys_emp ae ON s.audit_emp_code=ae.emp_code
                    WHERE (%s='' OR s.check_no LIKE %s)
                    ORDER BY s.check_no DESC
                """
                like_kw = f"%{keyword}%"
                cursor.execute(sql, (keyword, like_kw))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询盘点单失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                warehouse_code = (request.form.get("warehouse_code") or "").strip()
                check_type = (request.form.get("check_type") or "全盘").strip()
                remark = (request.form.get("remark") or "").strip() or None

                check_no = generate_bill_no(cursor, "PD", "stock_check_main", "check_no")
                sql = """
                    INSERT INTO stock_check_main(
                        check_no, warehouse_code, check_date,
                        check_type, create_emp_code, bill_status, remark
                    ) VALUES (%s, %s, NOW(), %s, %s, '草稿', %s)
                """
                cursor.execute(sql, (check_no, warehouse_code, check_type, session.get("emp_code"), remark))
                conn.commit()
                return json_ok("盘点单创建成功", {"check_no": check_no})

            if action == "delete":
                check_no = (request.form.get("check_no") or "").strip()
                cursor.execute("DELETE FROM stock_check_main WHERE check_no=%s", (check_no,))

            elif action == "audit":
                check_no = (request.form.get("check_no") or "").strip()

                cursor.execute("SELECT * FROM stock_check_main WHERE check_no=%s", (check_no,))
                main_row = cursor.fetchone()
                if not main_row:
                    return json_fail("盘点单不存在")

                cursor.execute(
                    """
                    SELECT detail_id, material_code, location_code,
                           system_qty, actual_qty, profit_qty, loss_qty
                    FROM stock_check_detail
                    WHERE check_no=%s
                    """,
                    (check_no,),
                )
                details = cursor.fetchall()
                if not details:
                    return json_fail("盘点单没有明细，不能审核")

                # 审核盘点：差异写库存台账
                for d in details:
                    system_qty = float(d["system_qty"])
                    actual_qty = float(d["actual_qty"])
                    profit_qty = float(d["profit_qty"])
                    loss_qty = float(d["loss_qty"])

                    # 如果前端没填盈亏数量，后端自动按账面和实盘差额计算
                    if profit_qty == 0 and loss_qty == 0:
                        diff = actual_qty - system_qty
                        if diff > 0:
                            profit_qty = diff
                        elif diff < 0:
                            loss_qty = abs(diff)

                    if profit_qty > 0:
                        append_stock_ledger(
                            cursor,
                            d["material_code"],
                            main_row["warehouse_code"],
                            d["location_code"],
                            in_qty=profit_qty,
                            out_qty=0,
                            rel_bill_no=check_no,
                            rel_bill_type="盘盈",
                            remark="盘点审核自动记账",
                        )
                    if loss_qty > 0:
                        append_stock_ledger(
                            cursor,
                            d["material_code"],
                            main_row["warehouse_code"],
                            d["location_code"],
                            in_qty=0,
                            out_qty=loss_qty,
                            rel_bill_no=check_no,
                            rel_bill_type="盘亏",
                            remark="盘点审核自动记账",
                        )

                    cursor.execute(
                        """
                        UPDATE stock_check_detail
                        SET profit_qty=%s, loss_qty=%s
                        WHERE detail_id=%s
                        """,
                        (profit_qty, loss_qty, d["detail_id"]),
                    )

                cursor.execute(
                    """
                    UPDATE stock_check_main
                    SET bill_status='已审核', audit_emp_code=%s, audit_date=NOW()
                    WHERE check_no=%s
                    """,
                    (session.get("emp_code"), check_no),
                )

            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("盘点单操作成功")
    except Exception as exc:
        return json_fail(f"盘点单操作失败：{exc}")


# ---------------------------
# 库存盘点明细
# ---------------------------
@app.route("/api/stock_check_detail", methods=["GET", "POST"])
@login_required
def stock_check_detail_api():
    if request.method == "GET":
        check_no = (request.args.get("check_no") or "").strip()
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT d.detail_id, d.check_no, d.material_code, m.material_name,
                           d.location_code, d.system_qty, d.actual_qty,
                           d.profit_qty, d.loss_qty, d.remark
                    FROM stock_check_detail d
                    LEFT JOIN material m ON d.material_code=m.material_code
                    WHERE d.check_no=%s
                    ORDER BY d.detail_id
                """
                cursor.execute(sql, (check_no,))
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询盘点明细失败：{exc}")

    action = request.form.get("action")
    try:
        with db_cursor() as (conn, cursor):
            if action == "add":
                check_no = (request.form.get("check_no") or "").strip()
                material_code = (request.form.get("material_code") or "").strip()
                location_code = (request.form.get("location_code") or "").strip()
                actual_qty = float(request.form.get("actual_qty") or 0)
                remark = (request.form.get("remark") or "").strip() or None

                # 盘点明细新增时自动带入系统数量（从库存台账当前结存取值）
                cursor.execute("SELECT warehouse_code FROM stock_check_main WHERE check_no=%s", (check_no,))
                main_row = cursor.fetchone()
                if not main_row:
                    return json_fail("盘点主单不存在")

                system_qty = get_current_balance(cursor, material_code, main_row["warehouse_code"], location_code)
                diff = actual_qty - system_qty
                profit_qty = diff if diff > 0 else 0
                loss_qty = abs(diff) if diff < 0 else 0

                sql = """
                    INSERT INTO stock_check_detail(
                        check_no, material_code, location_code,
                        system_qty, actual_qty, profit_qty, loss_qty, remark
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(
                    sql,
                    (check_no, material_code, location_code, system_qty, actual_qty, profit_qty, loss_qty, remark),
                )

            elif action == "delete":
                detail_id = request.form.get("detail_id")
                cursor.execute("DELETE FROM stock_check_detail WHERE detail_id=%s", (detail_id,))

            else:
                return json_fail("不支持的操作类型")

            conn.commit()
            return json_ok("盘点明细操作成功")
    except Exception as exc:
        return json_fail(f"盘点明细操作失败：{exc}")


# ---------------------------
# 财务审批：统一待审单据池
# ---------------------------
@app.route("/api/finance_approval", methods=["GET", "POST"])
@login_required
def finance_approval_api():
    """
    财务审批统一接口：
    - GET：查询待审单据
    - POST：执行通过/驳回
    """
    if request.method == "GET":
        try:
            with db_cursor() as (_, cursor):
                sql = """
                    SELECT 'material_apply' AS bill_table, '需求申请' AS bill_type, apply_no AS bill_no,
                           bill_status, apply_date AS bill_date, total_qty AS total_value
                    FROM material_apply WHERE bill_status='待审'
                    UNION ALL
                    SELECT 'po_main' AS bill_table, '采购订单' AS bill_type, po_no AS bill_no,
                           bill_status, order_date AS bill_date, total_amount AS total_value
                    FROM po_main WHERE bill_status='待审'
                    UNION ALL
                    SELECT 'in_order_main' AS bill_table, '入库单' AS bill_type, in_no AS bill_no,
                           bill_status, in_date AS bill_date, total_qty AS total_value
                    FROM in_order_main WHERE bill_status='待审'
                    UNION ALL
                    SELECT 'out_order_main' AS bill_table, '出库单' AS bill_type, out_no AS bill_no,
                           bill_status, out_date AS bill_date, total_qty AS total_value
                    FROM out_order_main WHERE bill_status='待审'
                    ORDER BY bill_date DESC
                """
                cursor.execute(sql)
                return json_ok(data=cursor.fetchall())
        except Exception as exc:
            return json_fail(f"查询财务待审数据失败：{exc}")

    bill_table = (request.form.get("bill_table") or "").strip()
    bill_no = (request.form.get("bill_no") or "").strip()
    result = (request.form.get("result") or "通过").strip()
    opinion = (request.form.get("opinion") or "").strip() or "无"

    table_config = {
        "material_apply": {
            "pk": "apply_no",
            "status": "bill_status",
            "audit_emp": "audit_emp_code",
            "audit_date": "audit_date",
            "remark": "audit_remark",
            "approve_value": "已审",
            "reject_value": "驳回",
        },
        "po_main": {
            "pk": "po_no",
            "status": "bill_status",
            "audit_emp": "audit_emp_code",
            "audit_date": "audit_date",
            "remark": "remark",
            "approve_value": "已审",
            "reject_value": "驳回",
        },
        "in_order_main": {
            "pk": "in_no",
            "status": "bill_status",
            "audit_emp": "audit_emp_code",
            "audit_date": "audit_date",
            "remark": "remark",
            "approve_value": "已审",
            "reject_value": "作废",
        },
        "out_order_main": {
            "pk": "out_no",
            "status": "bill_status",
            "audit_emp": "audit_emp_code",
            "audit_date": "audit_date",
            "remark": "remark",
            "approve_value": "已审",
            "reject_value": "作废",
        },
    }

    if bill_table not in table_config:
        return json_fail("不支持的单据类型")

    cfg = table_config[bill_table]
    new_status = cfg["approve_value"] if result == "通过" else cfg["reject_value"]

    try:
        with db_cursor() as (conn, cursor):
            # 先查原备注，避免覆盖已有业务备注
            cursor.execute(f"SELECT {cfg['remark']} AS old_remark FROM {bill_table} WHERE {cfg['pk']}=%s", (bill_no,))
            row = cursor.fetchone()
            if not row:
                return json_fail("待审批单据不存在")

            audit_text = f"财务审批[{result}]：{opinion}"
            merged_remark = append_audit_remark(row["old_remark"], audit_text)

            sql = f"""
                UPDATE {bill_table}
                SET {cfg['status']}=%s,
                    {cfg['audit_emp']}=%s,
                    {cfg['audit_date']}=NOW(),
                    {cfg['remark']}=%s
                WHERE {cfg['pk']}=%s
            """
            cursor.execute(sql, (new_status, session.get("emp_code"), merged_remark, bill_no))
            conn.commit()
            return json_ok("财务审批处理成功")
    except Exception as exc:
        return json_fail(f"财务审批处理失败：{exc}")


# ---------------------------
# 报表接口：采购报表
# ---------------------------
@app.route("/api/report/purchase", methods=["GET"])
@login_required
def purchase_report_api():
    try:
        with db_cursor() as (_, cursor):
            sql = """
                SELECT
                    DATE_FORMAT(order_date, '%Y-%m') AS stat_month,
                    p.supplier_code,
                    s.supplier_name,
                    COUNT(*) AS po_count,
                    SUM(total_amount) AS total_amount
                FROM po_main p
                LEFT JOIN supplier s ON p.supplier_code=s.supplier_code
                GROUP BY DATE_FORMAT(order_date, '%Y-%m'), p.supplier_code, s.supplier_name
                ORDER BY stat_month DESC, total_amount DESC
            """
            cursor.execute(sql)
            rows = cursor.fetchall()
            return json_ok(data=rows)
    except Exception as exc:
        return json_fail(f"查询采购报表失败：{exc}")


# ---------------------------
# 报表接口：库存报表（含安全库存预警）
# ---------------------------
@app.route("/api/report/stock", methods=["GET"])
@login_required
def stock_report_api():
    try:
        with db_cursor() as (_, cursor):
            sql = """
                SELECT
                    m.material_code,
                    m.material_name,
                    m.unit,
                    m.safe_qty,
                    IFNULL(t.balance_qty, 0) AS current_balance,
                    CASE
                        WHEN IFNULL(t.balance_qty, 0) < m.safe_qty THEN '低于安全库存'
                        ELSE '库存正常'
                    END AS stock_warning
                FROM material m
                LEFT JOIN (
                    SELECT a.material_code, a.balance_qty
                    FROM stock_ledger a
                    INNER JOIN (
                        SELECT material_code, MAX(ledger_id) AS max_ledger_id
                        FROM stock_ledger
                        GROUP BY material_code
                    ) b ON a.ledger_id=b.max_ledger_id
                ) t ON m.material_code=t.material_code
                ORDER BY m.material_code
            """
            cursor.execute(sql)
            return json_ok(data=cursor.fetchall())
    except Exception as exc:
        return json_fail(f"查询库存报表失败：{exc}")


# ---------------------------
# 程序入口
# ---------------------------
if __name__ == "__main__":
    # debug=True 方便小白调试，生产环境请改为 False
    app.run(host="0.0.0.0", port=5000, debug=True)
