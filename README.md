# 签还 · 社区玩具馆套件归还工位

青槐社区玩具馆借出带零件清单的益智套件。志愿者用群聊记返还日期，用纸表清点实物。延期消息容易挤占原工位，停馆或练习预约混入归还量，赶班时还会把仍缺零件的套件放回货架。

签还提供纯后端 JSON API。馆员从套件流通单接续预约、到馆、分件清点、缺件追收，值班负责人用开馆日预测调整检查时段，借用岗读取可用货架与清点凭证。

| 角色 | 演示账号及密码 | 操作 |
|---|---|---|
| admin | admin / admin-hexin-demo | 发布开馆日与工位量，按预测调班，关闭当天工位 |
| operator | operator / operator-hexin-demo | 借出、预约和换日、确认到馆、清点和追收、申请预测 |
| viewer | viewer / viewer-hexin-demo | 查看工位、预测、收件清单和货架 |

## 一个归还班次

1. 08:45，操作员用 11 月 25 日至 12 月 1 日的工位日历请求预测。11 月 30 日和 12 月 1 日的停馆日输出 0。
2. 09:00，归还票 RET-755 从 11 月 26 日改到 25 日，原工位释放，重试当天预约返回同一张预约。
3. 09:10，两张归还票已用掉 30 分钟。管理员按预测将当日值班扩大到 45 分钟，第三张票获得工位。
4. 10:00，操作员接收 RET-755 的弹射力学盒。未录齐分件清单时无法结束清点，也不能关闭日工位。
5. 10:20，清点发现固定夹应有 6 个，实际只有 4 个。套件进入缺件隔离，原预约已履行，借用岗不能发出该盒。
6. 11:45，两次分别收到一个固定夹。系统保留原清点和两条追收记录，补齐后才能再次发出。
7. 16:45，管理员结束日工位。未到馆预约释放，实际完成的清点进入日计数。

## 快速启动

    cp .env.example .env
    docker compose up -d --build --wait
    curl http://127.0.0.1:18364/health
    curl http://127.0.0.1:18364/openapi.json
    docker compose exec -T backend python -m scripts.seed_demo

网关 18364，API 19364，PostgreSQL 17864。开发时可单独启动 db 和 redis，按照 backend/requirements.txt 安装 Python 依赖，再从 backend 目录使用 Compose 所列的相同环境变量运行 API 及 worker 命令。服务配置中的 SEED_DEMO 控制演示初始化。

登录接口 /auth/login 接受 username 和 password，领域接口要求 Bearer token。主要动作见 /openapi.json。POST /bench/windows/{day} 由管理员发布新开放日或停馆日。Demo 历史及日历使用固定日期便于复跑。

## 预测口径

- 输入为每日已检查归还数，实际到馆方可进入完成清点，预约数和补件记录不记作新的归还。模型剔除未开放日及练习日。
- 泊松回归基于前一开放日、之前五个开放日的均值和星期单热编码。按时间保留尾段测一日步长的 MAE。之后用全部历史重拟合，开放日递推均值，停馆日不加入滞后队列。
- 规划工作量取预测泊松分布的 90% 分位，与值班分钟除以每件标准清点用时所得的工作量上限相比较。调班必须引用该日预测，工位量不得低于已占用量。
- 合成的历史归还量验证 API 和流程。预测时段还需预先发布完整日历，28 个可用工作日是本实现的最小训练样本。

## 主要文件

| 目录 | 职责 |
|---|---|
| backend/domain | 流通、预约、工作台、清点追收、时序预测和演示数据 |
| backend/migrations | 套件关系、预约约束、原始清点与追收、日计数与调班依据 |
| backend/core | FastAPI、JWT、审计、数据库和队列 |

工位 open、closed、holiday 状态定义于 020_inspection_bench.sql，并由 bench.py、bench_views.py、calendar.py 使用。返还票 out、arrived、shortage、returned 在 010_kit_circulation.sql 定义，流通、预约、清点及追收使用该组状态。

代码使用 MIT License。
