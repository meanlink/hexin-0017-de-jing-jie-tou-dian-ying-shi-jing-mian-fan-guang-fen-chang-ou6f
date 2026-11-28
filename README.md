# 地镜 · 街头电影湿镜面反光分场

北岸独立短片组在同一街口拍摄分散于不同日期的外景镜头。场记原来按地块整理照片，方向相反的镜头可能混入同一通告，换角度后旧测次仍被沿用。场务掌握的地面清场时间又在另一张表上。

服务将镜头光轴、地块开放时间、反光读数和签发通告连起来。摄影助理录入试拍，后台生成反光连续性候选组，外景统筹选择照度相近、光轴一致的试拍并占用合法时段，工作人员领取有效的通告。

## 启动

```sh
cp .env.example .env
docker compose up --build --wait
curl http://127.0.0.1:18366/health
curl http://127.0.0.1:18366/openapi.json
docker compose exec backend python -m scripts.seed_demo
```

网关端口 18366，API 19366，数据库 17866，均绑定本机。容器包括 Nginx、FastAPI、worker、PostgreSQL 和 Redis。Python 3.11 本地开发在 `backend` 安装 `requirements.txt`，设置项目名 `PROJECT_ID`、数据库 `DATABASE_URL`、Redis `REDIS_URL`、JWT 密钥 `JWT_SECRET`，运行 `uvicorn main:app` 和 `python -m core.queue_worker`。`SEED_DEMO` 控制演示播种。

| 账号 | 演示密码 | 业务权限 |
|---|---|---|
| admin | admin-hexin-demo | 调整地块开放、签发或撤销通告、查看审计 |
| operator | operator-hexin-demo | 登记镜头和反光测次、请求分组 |
| viewer | viewer-hexin-demo | 查询现场读数、分组和可用通告 |

在 `POST /auth/login` 输入上述用户名和密码换取令牌，后续 API 请求附带 `Authorization: Bearer <token>`。用种子拍摄日 `2026-11-25` 查看 `GET /reflection-takes?day=2026-11-25`。往 `POST /reflection-surveys` 发送 `{"day":"2026-11-25","threshold":0.8}`，轮询 `GET /jobs/{id}`。同一组里的两条正向试拍可以签发，反向试拍会被拒绝。首次签发后，外景组从 `GET /call-sheets/{id}/dispatch` 获取行程。

两队合排：`POST /joint-plans` 提交 `{"survey_id":<id>,"units":["甲组","乙组"],"cluster":<可选>}` 取得排法，`POST /joint-plans/{id}/confirm` 由 admin 一次签发两张通告。确认不重复开单，重试已签的排法会拿回原来的两张通告；若期间别组抢走档期或地块开放时间被缩短，确认返回 409 并附上按当前条件重算的新排法，原排法作废，两队都不签发。

## 数据和算法

- 角度（度）、亮部比、波纹强度和暖光比按当日标准差缩放，亮部列权重为 1.25。使用 Ward 层次聚类最小化合并造成的组内平方和增量。阈值定义合并边界，原始测次顺序固定，组号按首个测次 ID 排序。
- 分组不允许少于四个测次或少于两个镜头。新增测次后，请求签发时检查原分组的快照边界。测次按镜头、地块和表计号去重。
- 两队合排只在一个分组（同光轴、同反光组）内选镜：每个镜头至多一条试拍、每队至少两镜，两队不共用地块时段、队内时段也不重叠。先最大化排入的镜头数，镜头数相同时最小化两队“组内平方偏差”之和；偏差用原始反光读数（角度、亮部比、波纹、暖光比）计算，而非标准化后的聚类特征。
- 通告写入在数据库事务中处理，拦截跨轴、超清场时限、同组时段冲突、同地块冲突和同一镜头重复签发。布景条件变化时先撤销旧通告，调整开放窗口再签发。
- `backend/domain` 持有镜头、地块、分组、通告、指定时段和撤销逻辑。三个领域 SQL 迁移约束枚举、时间与关联。轴枚举见 `010_scene_notes.sql` 和 `inputs.py`，角色见 `001_core.sql` 和各路由依赖。

采用仓库内 [MIT 许可证](LICENSE)。
