# 中小型制造工厂物资采购与仓储管理系统（小白专属运行手册）

本项目技术栈固定为：
- MySQL 8.0（数据库）
- Navicat（数据库可视化工具）
- Python + Flask（后端）
- Bootstrap5 + jQuery（前端）

项目已覆盖以下业务模块：
1. 基础信息管理
2. 物料需求管理
3. 采购管理
4. 质检管理
5. 入库管理
6. 出库管理
7. 库存管控
8. 财务审批
9. 统计报表

---

## 一、环境准备（一步一步照做）

### 1. 安装 Python（建议 3.10 或 3.11）
- 官网下载地址：https://www.python.org/downloads/
- 安装时必须勾选：Add Python to PATH
- 安装完成后，在命令行输入：

```bash
python --version
```

看到版本号就说明 Python 安装成功。

### 2. 安装 MySQL 8.0
- 官网下载地址：https://dev.mysql.com/downloads/mysql/
- 安装时请记住你设置的 root 密码（后面要写到 config.py）
- 默认端口一般是 3306

### 3. 安装 Navicat（可使用 Navicat for MySQL）
- 官网下载地址：https://www.navicat.com/en/download/navicat-for-mysql
- 安装完成后，先创建到本机 MySQL 的连接：
  - 主机：localhost
  - 端口：3306
  - 用户名：root
  - 密码：你安装 MySQL 时设置的密码

### 4. 安装 VSCode（可选但推荐）
- 官网下载地址：https://code.visualstudio.com/

---

## 二、数据库创建步骤（Navicat 图形化执行）

### 第 1 步：执行建表脚本
1. 打开 Navicat，连接到 MySQL。
2. 右键你的连接，选择“新建查询”。
3. 打开项目中的文件：sql/create_tables.sql。
4. 全选 SQL 后点击“运行”。
5. 运行成功后会生成数据库 factory_warehouse 和全部业务表。

### 第 2 步：执行测试数据脚本
1. 再新建一个查询窗口。
2. 打开文件：sql/test_data.sql。
3. 全选并运行。
4. 成功后会写入：部门、员工、管理员账号、物料、供应商、仓库库位和示例业务单据。

---

## 三、项目启动步骤（VSCode 运行）

### 1. 打开项目目录
在 VSCode 中打开本项目根目录：

- factory_warehouse

### 2. 安装依赖
在终端进入项目目录后执行：

```bash
pip install -r requirements.txt
```

### 3. 修改数据库配置
打开 config.py，重点改这几项：

- DB_HOST
- DB_PORT
- DB_USER
- DB_PASSWORD
- DB_NAME

默认写的是：
- host=localhost
- port=3306
- user=root
- password=123456
- db=factory_warehouse

如果你的 MySQL 密码不是 123456，一定要改成自己的真实密码。

### 4. 启动项目
在项目目录执行：

```bash
python app.py
```

终端看到类似输出说明启动成功：
- Running on http://127.0.0.1:5000

---

## 四、登录与功能测试

### 1. 打开系统
浏览器访问：
- http://127.0.0.1:5000

### 2. 测试账号
- 账号：admin
- 密码：123456

### 3. 建议测试路径（完整闭环）
1. 进入“采购管理 -> 采购订单”，新建采购单并审核。
2. 在“采购订单/质检管理”创建质检单并判定“合格”。
3. 进入“库存管理 -> 入库单管理”，新建入库单、录明细并审核。
4. 进入“库存管理 -> 出库单管理”，新建出库单、录明细并审核（库存不足会阻止审核）。
5. 在“库存台账”查看自动生成的收发存流水。
6. 在“统计报表”查看采购与库存报表。
7. 在“系统首页”查看财务审批待审列表和低库存预警。

---

## 五、常见问题排查（非常实用）

### 问题 1：启动时报端口占用（Address already in use）
解决方案：
1. 关闭占用 5000 端口的程序，或
2. 在 app.py 中把端口改成其他值（例如 5001）

### 问题 2：数据库连接失败（Access denied / Can't connect）
解决方案：
1. 检查 config.py 的账号密码是否正确。
2. 确认 MySQL 服务已启动。
3. 确认端口是 3306（或你实际端口）。
4. 在 Navicat 先测试连接是否成功。

### 问题 3：执行 SQL 报外键错误
解决方案：
1. 必须先执行 create_tables.sql，再执行 test_data.sql。
2. 不要只执行部分 SQL 片段，尽量整文件执行。

### 问题 6：执行 test_data.sql 报 1146（Table ... doesn't exist）
典型报错示例：
- 1146 - Table 'factory_warehouse.stock_check_detail' doesn't exist

原因：
1. create_tables.sql 没有完整执行成功（中途报错后停止）。
2. 只执行了建表脚本的一部分。

解决方案：
1. 在 Navicat 新建查询窗口，完整执行 [factory_warehouse/sql/create_tables.sql](sql/create_tables.sql)。
2. 确认执行结果里没有任何报错（特别是 "Table already exists" 或外键错误）。
3. 再执行 [factory_warehouse/sql/test_data.sql](sql/test_data.sql)。
4. 如果仍报错，先执行：

```sql
USE factory_warehouse;
SHOW TABLES;
```

确认 `stock_check_detail`、`stock_check_main`、`stock_ledger` 等表是否存在。

### 问题 7：执行 create_tables.sql 报 1067（Invalid default value）
典型报错示例：
- 1067 - Invalid default value for 'coop_status'

原因：
1. 字段长度和默认值长度不匹配。
2. 例如状态字段定义过短，但默认值或业务值是更长中文（如“合作中”“已完成”“已审核”）。

解决方案：
1. 使用项目中的最新建表脚本 [factory_warehouse/sql/create_tables.sql](sql/create_tables.sql)。
2. 若你曾手工改过建表语句，请把相关状态字段改为 VARCHAR(10) 或更长。
3. 重新完整执行 create_tables.sql，再执行 test_data.sql。

### 问题 4：依赖安装失败
解决方案：
1. 升级 pip：

```bash
python -m pip install --upgrade pip
```

2. 再安装依赖：

```bash
pip install -r requirements.txt
```

3. 如网络慢，可换国内镜像（示例）：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 问题 5：登录失败
解决方案：
1. 确认已经执行 test_data.sql（admin 用户就在这里面）。
2. 确认输入账号密码为：admin / 123456。
3. 如果你改过数据库数据，检查 sys_emp 表中 admin 的密码 MD5 是否正确。

---

## 六、项目目录说明

```text
factory_warehouse/
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── sql/
│   ├── create_tables.sql
│   └── test_data.sql
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── index.html
│   ├── system/
│   ├── base_data/
│   ├── purchase/
│   ├── stock/
│   └── report/
└── static/
    ├── css/common.css
    └── js/common.js
```

---

## 七、给小白的建议

1. 先不要急着改业务逻辑，先完整跑通一次。
2. 每改一处代码，刷新页面看效果，避免一次改太多。
3. 遇到报错先看终端错误信息，再去对应文件定位。
4. 建议先熟悉这 4 个核心文件：
   - app.py（后端业务逻辑）
   - config.py（数据库配置）
   - templates/base.html（页面框架）
   - static/js/common.js（通用前端交互）

你已经拥有一套可运行、可扩展的制造工厂采购与仓储管理系统基础工程。后续可继续加权限控制、审批流、打印、导出 Excel 等高级功能。
