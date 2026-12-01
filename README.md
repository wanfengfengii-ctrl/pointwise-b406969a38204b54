# 榕桥剧场现场字幕服务

编务录入节目，导演在现场给出线索，领播按原号投递，场记核对观众实际见过的字。服务使用 Python 3.11 标准库、环回 HTTP 和三个 SQLite 文件。

## 运行

```sh
python3 -B -m show.http init --data .run
python3 -B -m show.http serve --data .run --port 8765
python3 -B check_project.py
python3 -B -m tests.test_workflow
```

`check_project.py` 由运行环境提供。最后一条命令在临时目录启动环回服务，按 `samples/` 中的输入演示等候、实显、收场及重开复领。测试使用固定请求顺序。`init` 可重复执行，保留已录入的草稿、稿次、裁决和封存。样例需显式提交。

## 准备节目

1. `POST /draft` 接收 `draft_id` 和 `draft`。后者为含 `lines` 数组的对象。句对象使用 `id`、`candidates` 和可选的 `cues`。候选使用 `id` 和字符串 `body`。`cues` 把线索名映射到本句非空候选标识数组。草稿接受未完成的对象，正式发布时核对字段。`GET /draft?draft_id=…` 读取编辑内容。
2. `POST /release` 接收 `draft_id`，返回 `release_id` 和 `lineup`。稿内句标识与句内候选标识分别唯一。至少有一句，每句至少有一份候选。发布对正文作 NFC 归一，保留空白与空字符串。冻结修订独立于后续草稿编辑。
3. `POST /open` 接收 `show_id`、`release_id`、`station`，返回固定句序与屏位。场次号唯一，已占用屏位拒绝再次开场。

## 现场投递

- `GET /start?show_id=…&line_id=…` 取得某句的起播原件。领播可按任意到件顺序送达。
- `POST /choose` 接收 `show_id`、`line_id`、`cue`、`operation_id`。返回该操作当时的 `remaining`、`order` 和 `delivery`。操作号在场内唯一，同号同参返回原首执。同号异参或空交集返回冲突，保留此前裁决。`GET /choice?show_id=…&operation_id=…` 领取完整首执，`GET /original?show_id=…&operation_id=…` 只领原件。
- `POST /deliver` 接收目标 `station` 和完整 `delivery` 对象。交接对象由起播或裁决入口签发，按原样转交。归属与当前屏位不一致时拒绝。较早件或重投返回现有实显结果。排在后面的有效句先保存，前句取得句终资格后按稿序开始。
- `GET /view?show_id=…` 返回 `screen`（首次开句前为空）、`active_line`（当前有资格推进的句位，播完为空）、`queued`、逐句 `lines` 和有序 `events`。屏面保留最近开启的一句。`lines` 中 `waiting` 表示尚无依据，`queued` 表示已有依据待开，`reading` 表示已开待续，`ended` 表示已结束。

已确定文字是剩余候选完整正文的最长公共前缀，逐 Unicode 码点比较。只有全部剩余正文一致才确定句终。事件类型为 `start`、`append`、`end`，分别记录实际开句、实际新增字符及实际句终。`append.text` 是实际新增的后缀。空正文或同文短句都可以结束句子；没有新增字符时仍可能产生 `end` 并开启后句。追加与句终各有实际采用的起播或裁决出处。

## 收场和复盘

- `POST /close` 接收 `show_id`。所有正式句均实际结束后返回固定的 `through` 事件序号并释放屏位。同场再次收场原样返回回执。
- `POST /seal` 接收 `show_id`、`seal_id`。根据正式收场边界核对事件、句序、实显正文和原出处，返回首执。同场同号重投返回原首执，封存号归属冲突或证据不全拒绝签存。
- `GET /read?seal_id=…` 返回已封存的逐句正文、有序事件及其出处、收场与封存回执。重启后可按原号读取。

JSON 请求字段须与接口相符。标识是前后无空白的非空字符串。错误体为 `{"error":{"code":"…","reason":"…"}}`，字段校验另给 `field`。字段错误为 422，未知标识为 404，操作、归属、状态或证据冲突为 409，错误 JSON 或查询编码为 400。以 `Content-Type: application/json` 发送 POST 请求。服务只监听 `127.0.0.1`。
