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

## 管理员

`wx_mini_user.is_admin` 使用 `1` 标记管理员，登录和个人中心接口返回布尔值。
管理员可从小程序「我的」进入「管理员 → 划水币调整」，按昵称或 ID 查找用户。
余额与流水在同一事务结算，流水记录管理员 ID 和选填的调整原因，接口会按原请求编号处理重试。

## 小游戏

新库先执行 `sql/20261202_create_game_tables.sql`。已建表的环境执行
`sql/20261202_seed_game_2048.sql`，初始化大厅条目和官方主题。种子数据可重复执行。
更新 Python 依赖后重启 API，接口在 `/api/v1/games`，请求与响应示例可从 FastAPI 的 `/docs` 查看。

- `app/api/games.py` 定义 HTTP 接口，`app/services/games.py` 维护主题归属、通用成绩查询和 2048 字段校验。
- `app/services/game_auth.py` 发放 90 秒一次性票据和 8 小时游戏会话。过期票据可按 `expires_at` 索引批量清理，时间使用北京时间。
- `app/services/game_assets.py` 用 Pillow 解析实际图片，复用现有 COS 配置写入私有对象。COS 凭据需要游戏对象前缀 `game-tiles/` 的读写权限，存储桶策略需将该前缀排除在匿名读取授权之外。读图地址有效期为 1 小时，主题列表重新加载时会重新签发。
- 新游戏复用 `game_catalog`、`game_score_record` 和会话接口，在服务层补游戏配置及专属结算校验。2048 首期保存客户端上报的个人成绩，公开排行或奖励需要增加服务端验分。
- 在服务端目录运行 `python tests/smoke_games.py`，可用内存数据库与模拟 COS 验证票据、上传权限及成绩幂等。
- `game_catalog.revival` 配置每次复活消耗的划水币，设置正整数开启。2048 复活走 `app/services/game_revival.py`，余额和流水在同一事务结算，流水显示「游戏：2048 复活」。

### 娃娃合成屋

已建游戏表的环境导入 `sql/20261203_seed_game_doll_merge.sql`。脚本建立游戏条目和两套官方主题，并按等级关联随 H5 发布的素材。
该游戏编码为 `doll_merge`，个人成绩包含 `maxLevel`、`dropCount` 和 `mergeCount`。复活统一使用钱包结算，成功后移除最靠近顶部的两只娃娃。初始化时复活费用留空，由 `game_catalog.revival` 配置。
