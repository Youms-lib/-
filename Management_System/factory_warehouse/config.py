# 系统配置文件 - 小白只需修改这里的 MySQL 连接信息即可
class Config:
    # ========== MySQL数据库连接配置 - 请修改为你自己的 Navicat 连接信息 ==========
    DB_HOST = 'localhost'    # 数据库主机地址，本地安装填 localhost
    DB_PORT = 3306           # MySQL 端口号，默认都是 3306
    DB_USER = 'root'         # 你的 MySQL 用户名，默认一般是 root
    DB_PASSWORD = '123456'   # 你的 MySQL 登录密码，一定要改成自己的
    DB_NAME = 'factory_warehouse'  # 数据库名称，和建表 SQL 里的保持一致

    # ========== Flask系统配置 - 小白无需修改 ==========
    SECRET_KEY = 'factory_warehouse_2026_secret_key_abc123'  # 系统加密密钥
    JSON_AS_ASCII = False     # 解决 Flask 返回中文乱码问题
    TEMPLATES_AUTO_RELOAD = True  # 模板文件自动刷新，开发调试用
