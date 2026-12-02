## 创建虚拟环境

python -m venv .venv

## 激活虚拟环境

### Windows：

.venv\Scripts\activate

### Linux / Mac：

source .venv/bin/activate

## 安装依赖

pip install -r requirements.txt

## 启动服务

uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

微信登录接口 `POST /api/v1/auth/wechat/login` 会从已启用的 `system_config` 记录读取 `WECHAT_APP_ID`、`WECHAT_APP_SECRET`，并调用微信 `jscode2session` 获取真实 OpenID。

通用静态图片上传接口为 `POST /api/v1/storage/upload?directory=uploads`（multipart 字段名 `file`，目录可选 `uploads`、`images`、`avatars`）；头像上传接口为 `POST /api/v1/storage/avatar`。COS 配置从已启用的 `system_config` 读取：`TENCENT_COS_BUCKET`、`TENCENT_COS_SECRET_ID`、`TENCENT_COS_SECRET_KEY`、`TENCENT_COS_DOMAIN`、`TENCENT_COS_REGION`。

聊天搭子模块先执行 `sql/20260828_create_chat_companion_tables.sql`，再将 `system_config.DIFY_CHAT_API_KEY` 替换为 Dify 对话应用的真实 App API Key。服务端通过 `/api/v1/chat-companion` 代理 Dify SSE，前端不接触密钥。生产环境建议将 `DIFY_CHAT_BASE_URL` 配置为 HTTPS 地址。

## 小程序个人中心与站内消息

先部署 `sql/20261202_create_wx_profile_and_inbox_tables.sql`，再执行
`sql/20261202_seed_wx_profile_defaults.sql`。已建表的环境直接执行初始化文件。
重复执行初始化文件会保留已经存在的运营配置和任务。

- 签到奖励、等级和常见问题分别读取 `system_config` 的 `WX_CHECKIN_REWARD`、`WX_LEVEL_RULES`、`WX_HELP_FAQ`。JSON 结构见初始化文件。
- 任务定义在 `wx_task_definition`，业务事件通过 `app/services/user_tasks.py` 的 `record_task_event` 记录。任务完成时保存奖励快照，到账走 `app/services/assets.py` 的资产流水。
- 全员公告由运营写入 `wx_inbox_message`，初始化文件末尾有发布模板。公告发布时间、失效时间和新业务表的时间字段都用北京时间。个人通知走 `app/services/inbox.py` 的 `stage_personal_message`，与对应业务一起提交。
- 在服务端目录运行 `python tests/smoke_mini_profile.py`，可用内存数据库验证签到、领奖、历史报告和已读行为。
