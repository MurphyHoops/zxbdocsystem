# 企业文档管理系统

## 项目简介
本项目是一个基于Django和Vue.js的企业文档管理系统，提供文档模板管理、企业客户管理、文档浏览与打印、企业信息管理与会员充值等功能。

## 技术栈
- 后端：Django 5.1
- 前端：Vue.js 3.x + Element UI
- 数据库：MySQL 8.x
- 文档管理：Papermerge
- 支付集成：Wechatpy，alipay-sdk-python

## 功能特性
- 用户认证与权限管理
- 企业客户管理
- 文档模板管理
- 文档生成与预览
- 会员充值（微信/支付宝支付）
- 企业信息管理

## 开发环境要求
- Python 3.8+
- Node.js 16+
- MySQL 8.x
- npm 8+

## 安装说明
1. 克隆项目
```bash
git clone [项目地址]
cd [项目目录]
```

2. 后端设置
```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 安装依赖
pip install -r requirements.txt

# 配置数据库
# 编辑 .env 文件，设置数据库连接信息

# 运行数据库迁移
python manage.py migrate

# 创建超级用户
python manage.py createsuperuser

# 启动开发服务器
python manage.py runserver
```

3. 前端设置
```bash
cd frontend
npm install
npm run serve
```

## 项目结构
```
docsystem/
├── backend/           # Django后端项目
│   ├── apps/         # Django应用
│   ├── config/       # 项目配置
│   └── manage.py
├── frontend/         # Vue.js前端项目
├── requirements.txt  # Python依赖
└── README.md
```

## 开发团队
[团队信息]

## 许可证
[许可证信息] 