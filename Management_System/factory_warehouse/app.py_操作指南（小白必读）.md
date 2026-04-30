# app.py 小白操作与修改指南

> **给完全不懂代码的人看的**：这份指南教你如何理解、修改和扩展 app.py

---

## 目录
1. [app.py 是什么？](#apppy-是什么)
2. [文件总体结构](#文件总体结构)
3. [各个部分详细解说](#各个部分详细解说)
4. [如何找到我想要的代码](#如何找到我想要的代码)
5. [常见修改示例](#常见修改示例)
6. [调试技巧](#调试技巧)

---

## app.py 是什么？

### 简单理解

```
网站用户 ←→ app.py ←→ 数据库
         处理逻辑、验证、计算
```

**app.py 的职责：**

```
用户在网页上的每一个操作 → 发送请求到 app.py → app.py 处理 → 返回结果给用户

具体流程：
1. 用户输入账号密码 → app.py 验证 → 放行进入系统
2. 用户点击"新增物料" → app.py 接收数据 → 写入数据库 → 返回成功提示
3. 用户查看库存 → app.py 查询数据库 → 计算结存 → 显示给用户
4. 用户点击"审核入库单" → app.py 验证数据 → 写入库存台账 → 库存增加
```

---

## 文件总体结构

打开 `app.py`，从上到下一共分为 5 个大部分：

```python
# ========== 第1部分：导入和初始化 ==========
import hashlib
from contextlib import contextmanager
...
app = Flask(__name__)


# ========== 第2部分：工具函数（各种助手函数） ==========
def md5_text(plain_text: str) -> str:
    ...

def json_ok(message="操作成功", data=None):
    ...

def get_conn():
    ...

@contextmanager
def db_cursor():
    ...

def login_required(func):
    ...

def generate_bill_no(cursor, prefix, ...):
    ...

def get_current_balance(cursor, ...):
    ...


# ========== 第3部分：页面路由（返回网页） ==========
@app.route("/")
def root():
    return redirect(url_for("login"))

@app.route("/login")
def login():
    return render_template("login.html")

@app.route("/index")
def index():
    return render_template("index.html")

... 还有很多 @app.route("/xxxx") ...


# ========== 第4部分：API接口（返回数据） ==========
@app.route("/api/dept", methods=["GET", "POST"])
def dept_api():
    ...

@app.route("/api/material", methods=["GET", "POST"])
def material_api():
    ...

... 还有很多 @app.route("/api/xxxx") ...


# ========== 第5部分：启动服务器 ==========
if __name__ == "__main__":
    app.run(debug=True, port=5000)
```

---

## 各个部分详细解说

### 第1部分：导入和初始化

```python
# 这些都是"导入外部库"，就像安装了某个工具一样
import hashlib                              # 加密工具
from contextlib import contextmanager       # 上下文管理工具
from datetime import datetime               # 日期时间工具
from decimal import Decimal                 # 精确计算金额用

import pymysql                              # MySQL数据库驱动
from flask import Flask, jsonify, ...       # Flask网页框架

from config import Config                   # 从 config.py 导入配置

# 创建Flask应用实例（就像启动一个网页服务器）
app = Flask(__name__)
app.config.from_object(Config)  # 读取 config.py 的配置
```

**你不需要修改这部分**

---

### 第2部分：工具函数详解

这部分是各种"助手函数"，被其他函数调用。

#### 函数1：`md5_text()` - 密码加密

```python
def md5_text(plain_text: str) -> str:
    """把明文密码转成MD5密文"""
    return hashlib.md5(plain_text.encode("utf-8")).hexdigest()

# 使用例子：
user_password = "admin"
encrypted = md5_text(user_password)  # 返回一个加密的字符串
# 加密结果保存到数据库

# 用户登录时再输入密码，系统也加密它，然后对比：
input_password = "admin"
if md5_text(input_password) == database_password:  # 两个加密结果相同？
    print("密码正确，登录成功")
else:
    print("密码错误")
```

**重点：** 密码在数据库中永远是加密的，不是明文

---

#### 函数2：`json_ok()` 和 `json_fail()` - 统一返回格式

```python
def json_ok(message="操作成功", data=None):
    """API成功时的返回格式"""
    return jsonify({
        "success": True,
        "message": message,
        "data": serializable_value(data)
    })

def json_fail(message="操作失败", data=None):
    """API失败时的返回格式"""
    return jsonify({
        "success": False,
        "message": message,
        "data": serializable_value(data)
    })

# 使用例子：
# 成功时：
return json_ok("删除物料成功", {"material_code": "M0001"})
# 网页收到：{"success": true, "message": "删除物料成功", "data": {...}}

# 失败时：
return json_fail("物料不存在")
# 网页收到：{"success": false, "message": "物料不存在", "data": null}
```

**重点：** 所有API都用这两个函数返回，保持格式统一

---

#### 函数3：`get_conn()` - 创建数据库连接

```python
def get_conn():
    """创建MySQL连接"""
    return pymysql.connect(
        host=app.config["DB_HOST"],        # 从config.py读取
        port=app.config["DB_PORT"],
        user=app.config["DB_USER"],
        password=app.config["DB_PASSWORD"],
        database=app.config["DB_NAME"],
        charset="utf8mb4",                 # 支持中文
        cursorclass=pymysql.cursors.DictCursor,  # 返回字典形式的结果
        autocommit=False,  # 手工提交，不自动提交
    )

# 这个函数被 db_cursor() 调用，你不用直接调用它
```

---

#### 函数4：`db_cursor()` - 数据库游标管理器

```python
@contextmanager  # 这是一个特殊的装饰器，表示这是个"上下文管理器"
def db_cursor():
    """自动管理数据库连接：用完自动关闭"""
    conn = get_conn()           # 打开连接
    cursor = conn.cursor()      # 创建游标
    try:
        yield conn, cursor      # 提供给外面使用
    finally:
        cursor.close()          # 自动关闭游标
        conn.close()            # 自动关闭连接

# 使用方式：
with db_cursor() as (conn, cursor):
    # 开始使用数据库
    cursor.execute("SELECT * FROM material")
    results = cursor.fetchall()
    
    # 修改数据时需要提交
    cursor.execute("INSERT INTO material ...")
    conn.commit()
    
    # 离开 with 块时自动关闭连接
```

**好处：** 即使发生错误也会自动关闭连接，不会导致连接泄漏

---

#### 函数5：`login_required()` - 登录检查装饰器

```python
def login_required(func):
    """检查用户是否已登录的装饰器"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "emp_code" not in session:  # session 中没有 emp_code？
            return redirect(url_for("login"))  # 跳转到登录页
        return func(*args, **kwargs)  # 有的话就允许进入原函数
    return wrapper

# 使用方式：
@app.route("/index")
@login_required  # 加上这个装饰器
def index():
    return render_template("index.html")

# 流程：
# 1. 用户访问 /index
# 2. 先执行 login_required 装饰器
# 3. 检查 session 中是否有 "emp_code"
# 4. 有 → 进入 index() 函数
# 5. 没有 → 跳转到登录页
```

---

#### 函数6：`generate_bill_no()` - 生成单据号

```python
def generate_bill_no(cursor, prefix, table_name, field_name):
    """生成单据号，格式：前缀 + 年月 + 6位流水号"""
    
    # 获取当前年月
    ym = datetime.now().strftime("%Y%m")  # 202604
    like_code = f"{prefix}{ym}%"           # 如果前缀是CG，就是 CG202604%
    
    # 查询今天最后一个单据号
    sql = f"SELECT {field_name} AS bill_no FROM {table_name} 
            WHERE {field_name} LIKE %s 
            ORDER BY {field_name} DESC LIMIT 1"
    cursor.execute(sql, (like_code,))
    row = cursor.fetchone()
    
    if row:
        # 前面已经有单据了，序号+1
        last_no = row["bill_no"]            # CG202604000005
        seq = int(last_no[-6:]) + 1         # 取最后6位，+1
    else:
        # 今天第一个单据
        seq = 1
    
    # 组合成完整的单据号
    return f"{prefix}{ym}{seq:06d}"

# 使用例子：
# 生成采购单号
po_no = generate_bill_no(cursor, "CG", "po_main", "po_no")
# 可能返回：CG202604000001

# 生成入库单号
in_no = generate_bill_no(cursor, "RK", "in_order_main", "in_no")
# 可能返回：RK202604000001

# 每个月重新开始
# 4月生成：CG202604000001, CG202604000002
# 5月生成：CG202605000001, CG202605000002
```

---

#### 函数7：`get_current_balance()` - 查询物料库存

```python
def get_current_balance(cursor, material_code, warehouse_code, location_code):
    """查询某物料在某仓库某库位的最新库存数量"""
    
    sql = """
        SELECT balance_qty
        FROM stock_ledger
        WHERE material_code=%s 
          AND warehouse_code=%s 
          AND location_code=%s
        ORDER BY ledger_id DESC  -- 按ID倒序（最新的在前）
        LIMIT 1  -- 只取第1条（最新的）
    """
    cursor.execute(sql, (material_code, warehouse_code, location_code))
    row = cursor.fetchone()
    
    # 如果找到记录，返回balance_qty；找不到就返回0
    return float(row["balance_qty"]) if row else 0.0

# 使用例子：
balance = get_current_balance(cursor, "M0001", "WH01", "A01")
# 返回值：100.0
# 意思：物料M0001在WH01仓库的A01库位有100件

# 用于检查库存是否充足
if balance >= required_qty:
    print("库存充足，可以出库")
else:
    print("库存不足，禁止出库")
```

---

#### 函数8：`append_stock_ledger()` - 写入库存台账

```python
def append_stock_ledger(
    cursor,
    material_code,       # 物料编码
    warehouse_code,      # 仓库编码
    location_code,       # 库位编码
    in_qty,             # 入库数量
    out_qty,            # 出库数量
    rel_bill_no,        # 关联单据号
    rel_bill_type,      # 关联单据类型
    remark              # 备注
):
    """
    写入一条库存台账记录，自动计算新的结存数量
    这是整个系统最关键的函数！
    """
    
    # 第1步：查询前一条记录的结存
    prev_balance = get_current_balance(cursor, material_code, warehouse_code, location_code)
    # prev_balance 可能是 0（第一次），或者 100（前面已经有库存）
    
    # 第2步：计算本条记录的新结存
    new_balance = prev_balance + float(in_qty) - float(out_qty)
    # 入库：new_balance = prev_balance + in_qty
    # 出库：new_balance = prev_balance - out_qty
    # 例如：prev_balance=100, in_qty=50, out_qty=0 → new_balance=150
    # 例如：prev_balance=100, in_qty=0, out_qty=30 → new_balance=70
    
    # 第3步：写入数据库
    sql = """
        INSERT INTO stock_ledger(
            material_code, warehouse_code, location_code,
            in_qty, out_qty, balance_qty,
            occur_date, rel_bill_no, rel_bill_type, remark
        ) VALUES (%s, %s, %s, %s, %s, %s, NOW(), %s, %s, %s)
    """
    cursor.execute(sql, (
        material_code, warehouse_code, location_code,
        in_qty, out_qty, new_balance,
        rel_bill_no, rel_bill_type, remark
    ))
    
    # 返回新的结存数量
    return new_balance

# 使用例子1：入库100件
append_stock_ledger(
    cursor, "M0001", "WH01", "A01",
    in_qty=100, out_qty=0,
    rel_bill_no="RK202604001",
    rel_bill_type="采购入库",
    remark="采购订单PO202604001入库"
)
# 数据库中新增记录：
# in_qty=100, out_qty=0, balance_qty=100 (假设前面没有记录)

# 使用例子2：出库30件
append_stock_ledger(
    cursor, "M0001", "WH01", "A01",
    in_qty=0, out_qty=30,
    rel_bill_no="CK202604001",
    rel_bill_type="生产出库",
    remark="生产订单CK202604001需要"
)
# 数据库中新增记录：
# in_qty=0, out_qty=30, balance_qty=70 (100-30)
```

---

### 第3部分：页面路由

页面路由是返回网页（HTML）的函数。

#### 基本概念

```python
@app.route("/path")           # 这是装饰器，定义访问路径
def function_name():          # 函数名不重要
    return render_template("template.html")  # 返回一个网页
```

**流程：**
```
用户在浏览器访问：http://localhost:5000/index
↓
Flask匹配到 @app.route("/index")
↓
执行对应的函数
↓
返回对应的 HTML 模板
↓
用户看到网页
```

#### 常见的页面路由

```python
# 首页
@app.route("/index")
@login_required  # 需要登录才能访问
def index():
    return render_template("index.html", current_user=get_current_user())

# 物料管理页面
@app.route("/base/material")
@login_required
def material_page():
    return render_template("base_data/material_list.html", current_user=get_current_user())

# 采购订单页面
@app.route("/purchase/po")
@login_required
def po_page():
    return render_template("purchase/po_list.html", current_user=get_current_user())

# 入库单页面
@app.route("/stock/in-order")
@login_required
def in_order_page():
    return render_template("stock/in_order_list.html", current_user=get_current_user())
```

**规律：**
- 每个菜单都对应一个页面路由
- 返回对应的 HTML 模板文件
- 一般都需要 `@login_required` 装饰器

#### 如何添加新的页面

**需求：** 添加一个"财务审批"页面

```python
# 在 app.py 的页面路由部分添加：

@app.route("/finance/approval")  # 访问路径
@login_required
def finance_approval_page():
    return render_template("finance/approval.html", current_user=get_current_user())
```

然后在 `templates/finance/` 目录创建 `approval.html` 文件

然后在 `templates/sidebar_menu.html` 中添加菜单链接：
```html
<a href="/finance/approval">财务审批</a>
```

---

### 第4部分：API接口详解

API接口是返回数据（JSON）的函数，不返回网页。

#### 基本概念

```python
@app.route("/api/material", methods=["GET", "POST"])
def material_api():
    """
    GET 请求：查询物料数据
    POST 请求：新增/修改/删除物料
    """
    
    if request.method == "GET":
        # 处理查询请求
        ...
        return json_ok(data=results)  # 返回 JSON 数据
    
    # 处理新增/修改/删除请求
    action = request.form.get("action")  # 获取操作类型
    
    if action == "add":
        # 新增逻辑
        ...
        return json_ok("新增成功")
    
    elif action == "update":
        # 修改逻辑
        ...
        return json_ok("修改成功")
    
    elif action == "delete":
        # 删除逻辑
        ...
        return json_ok("删除成功")
```

#### 常见的API接口模式

所有API都遵循这个模式：

```python
@app.route("/api/xxxxx", methods=["GET", "POST"])
@login_required
def xxxxx_api():
    if request.method == "GET":
        # 查询数据
        keyword = request.args.get("keyword")  # 获取查询条件
        
        with db_cursor() as (_, cursor):
            sql = "SELECT * FROM table WHERE ... "
            cursor.execute(sql, (...))
            results = cursor.fetchall()
            return json_ok(data=results)
    
    # POST 请求：新增/修改/删除
    action = request.form.get("action")
    
    with db_cursor() as (conn, cursor):
        if action == "add":
            field1 = request.form.get("field1")  # 获取表单数据
            field2 = request.form.get("field2")
            sql = "INSERT INTO table(field1, field2) VALUES (%s, %s)"
            cursor.execute(sql, (field1, field2))
            
        elif action == "update":
            id = request.form.get("id")
            field1 = request.form.get("field1")
            sql = "UPDATE table SET field1=%s WHERE id=%s"
            cursor.execute(sql, (field1, id))
            
        elif action == "delete":
            id = request.form.get("id")
            sql = "DELETE FROM table WHERE id=%s"
            cursor.execute(sql, (id,))
        
        conn.commit()  # 提交数据库修改
        return json_ok("操作成功")
```

#### 关键API - 入库审核

这是系统中最复杂的API，也是最重要的：

```python
@app.route("/api/in_order", methods=["GET", "POST"])
@login_required
def in_order_api():
    if action == "audit":  # 审核入库单
        in_no = request.form.get("in_no")
        
        # 验证1：质检结果是否为合格
        cursor.execute(
            "SELECT check_result FROM check_order WHERE check_no=%s",
            (in_main["rel_check_no"],)
        )
        if check_row["check_result"] != "合格":
            return json_fail("质检不合格，禁止入库")
        
        # 查询入库单明细
        cursor.execute(
            "SELECT material_code, in_qty, location_code FROM in_order_detail WHERE in_no=%s",
            (in_no,)
        )
        details = cursor.fetchall()
        
        # 对每一行明细写入库存台账
        for row in details:
            append_stock_ledger(
                cursor, row["material_code"], ...,
                in_qty=row["in_qty"], out_qty=0,
                ...
            )
        
        # 更新入库单状态
        cursor.execute("UPDATE in_order_main SET bill_status='已审' WHERE in_no=%s", ...)
        
        conn.commit()
        return json_ok("入库审核成功")
```

---

## 如何找到我想要的代码

### 场景1：想改某个页面的功能

**例如：** 想改物料查询页面

```
步骤1：在VSCode中用 Ctrl+F 搜索 "material_page"
步骤2：找到这行：
@app.route("/base/material")
def material_page():
    return render_template("base_data/material_list.html")

步骤3：这个页面使用的是 material_list.html 这个模板
步骤4：所以要修改的是：templates/base_data/material_list.html 文件
```

### 场景2：想改某个数据操作

**例如：** 想改物料新增时的验证逻辑

```
步骤1：在VSCode中用 Ctrl+F 搜索 "@app.route("/api/material""
步骤2：找到 def material_api() 函数
步骤3：在这个函数中找 if action == "add": 部分
步骤4：在这里添加你的验证逻辑
```

### 场景3：想添加新的检查逻辑

**例如：** 入库审核时要检查库存是否超过最大值

```
步骤1：找到 in_order_api() 中的 audit 部分
步骤2：在 append_stock_ledger() 前添加：

# 检查新库存是否超过最大值
new_balance = ...  # 计算新库存
max_qty = ...  # 从物料表查询最大值
if new_balance > max_qty:
    return json_fail("入库后库存超过最大值，禁止入库")

步骤3：保存，重启 Flask
```

---

## 常见修改示例

### 修改示例1：添加字段验证

**需求：** 添加物料时要求编码非空

找到 `material_api()` 中的 `add` 部分：

```python
if action == "add":
    material_code = request.form.get("material_code") or ""
    material_code = material_code.strip()
    
    # 新增这个验证：
    if not material_code:
        return json_fail("物料编码不能为空")
    
    if len(material_code) > 18:
        return json_fail("物料编码长度不能超过18字符")
    
    # 其他代码...
```

### 修改示例2：添加业务规则

**需求：** 采购订单总金额不能超过10万元

找到 `po_main_api()` 中的 `add` 部分，在写入数据库前添加：

```python
# 查询采购明细的总金额
cursor.execute("SELECT SUM(amount) as total FROM po_detail WHERE po_no=%s", (po_no,))
result = cursor.fetchone()
total_amount = float(result["total"] or 0)

# 检查是否超过限额
if total_amount > 100000:
    return json_fail(f"采购总金额¥{total_amount}超过10万元限额，请先分单")

# 通过检查后继续处理...
```

### 修改示例3：添加操作日志

**需求：** 每次审核都要记录日志

在 app.py 开头添加：

```python
import logging

# 配置日志
logging.basicConfig(
    filename='audit.log',
    level=logging.INFO,
    format='%(asctime)s - %(message)s'
)
```

然后在审核代码中添加：

```python
if action == "audit":
    in_no = request.form.get("in_no")
    
    # ... 审核逻辑 ...
    
    # 记录日志
    logging.info(f"用户 {session.get('emp_code')} 审核了入库单 {in_no}")
    
    conn.commit()
    return json_ok("入库审核成功")
```

### 修改示例4：自动邮件通知

**需求：** 采购订单审核通过后自动发邮件

```python
# 在 app.py 开头添加：
import smtplib
from email.mime.text import MIMEText

def send_email(subject, body, to_email):
    """发送邮件通知"""
    sender = "admin@company.com"
    password = "your_password"
    
    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = sender
    msg['To'] = to_email
    
    server = smtplib.SMTP('smtp.qq.com', 587)
    server.login(sender, password)
    server.sendmail(sender, to_email, msg.as_string())
    server.quit()

# 然后在审核代码中：
if action == "audit":
    po_no = request.form.get("po_no")
    result = request.form.get("result")
    
    if result == "通过":
        # 查询采购员邮箱
        cursor.execute("SELECT email FROM sys_emp WHERE emp_code=%s", (create_emp_code,))
        emp = cursor.fetchone()
        
        # 发送邮件
        send_email(
            f"采购单 {po_no} 已审核通过",
            f"您的采购单 {po_no} 已经财务审核通过，请安排采购！",
            emp["email"]
        )
```

---

## 调试技巧

### 技巧1：添加调试输出

最简单的调试方法就是用 `print()`：

```python
if action == "add":
    material_code = request.form.get("material_code")
    material_name = request.form.get("material_name")
    
    # 调试：打印接收到的参数
    print(f"收到参数: code={material_code}, name={material_name}")
    
    # 调试：打印数据库操作前后
    print("即将插入数据库...")
    cursor.execute(sql, (...))
    print("插入完成")
    
    conn.commit()
    return json_ok("成功")
```

运行时在终端会看到这些输出，帮你判断出错在哪里。

### 技巧2：检查 session 内容

```python
# 在任何函数中，你可以查看当前用户是谁
@app.route("/test")
@login_required
def test():
    print("当前emp_code:", session.get("emp_code"))
    print("当前emp_name:", session.get("emp_name"))
    print("当前dept_code:", session.get("dept_code"))
    return json_ok("调试完成，检查终端输出")
```

### 技巧3：检查数据库查询结果

```python
# 查询后立即打印结果，检查是否符合预期
cursor.execute("SELECT * FROM material WHERE material_code=%s", (material_code,))
result = cursor.fetchone()

print("查询结果:", result)  # 看看数据库中是否有这条记录

if result:
    print("找到了：", result["material_name"])
else:
    print("没找到这个物料")
```

### 技巧4：增加错误消息的详细度

修改原来的代码：

```python
# 原来：
except Exception as exc:
    return json_fail(f"操作失败：{exc}")

# 改成：
except Exception as exc:
    import traceback
    error_msg = traceback.format_exc()
    print("发生错误：", error_msg)  # 在终端输出完整的错误堆栈
    return json_fail(f"操作失败：{str(exc)}")
```

### 技巧5：常见错误及解决

| 错误信息 | 原因 | 解决 |
|---------|------|------|
| 404 Not Found | 路由不存在或拼写错误 | 检查 @app.route 中的路径 |
| 500 Internal Server Error | 代码有错误 | 查看终端输出的错误信息 |
| "Can't connect to MySQL" | 数据库连接失败 | 检查 config.py 中的密码和MySQL是否启动 |
| "NoneType object has no attribute 'xxx'" | 查询返回为空 | 添加 `if result:` 检查 |
| 中文显示乱码 | 数据库编码问题 | 确保 get_conn() 中有 charset="utf8mb4" |

---

## 快速参考：常用代码片段

### 查询数据

```python
# 查询单条记录
cursor.execute("SELECT * FROM material WHERE material_code=%s", (code,))
result = cursor.fetchone()

# 查询多条记录
cursor.execute("SELECT * FROM material WHERE material_status='有效'")
results = cursor.fetchall()

# 分页查询
offset = (page - 1) * page_size
cursor.execute("SELECT * FROM material LIMIT %s OFFSET %s", (page_size, offset))
results = cursor.fetchall()
```

### 插入数据

```python
sql = "INSERT INTO material(material_code, material_name) VALUES (%s, %s)"
cursor.execute(sql, (code, name))
conn.commit()
```

### 更新数据

```python
sql = "UPDATE material SET material_name=%s WHERE material_code=%s"
cursor.execute(sql, (new_name, code))
conn.commit()
```

### 删除数据

```python
sql = "DELETE FROM material WHERE material_code=%s"
cursor.execute(sql, (code,))
conn.commit()
```

### 计数

```python
cursor.execute("SELECT COUNT(*) as c FROM material")
count = cursor.fetchone()["c"]
```

### 求和

```python
cursor.execute("SELECT SUM(in_qty) as total FROM stock_ledger")
total = cursor.fetchone()["total"]
```

---

## 总结

app.py 的核心就是：

```
用户请求 → Flask 路由匹配 → 函数处理 → 查询/修改数据库 → 返回结果 → 用户看到

要修改功能，就是：
1. 找到对应的函数
2. 添加/修改代码
3. 保存和重启Flask
4. 测试功能是否正常
```

**记住：** 90%的修改都在这两个地方：
- **页面路由**：修改前端页面
- **API接口**：修改数据处理逻辑

---

**祝你修改愉快！有问题随时问！** 🚀
