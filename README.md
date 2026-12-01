# 展册印装服务

小型博物馆印务间可以在一台机器上运行两个独立 HTTP 服务。印务端保存稿页、定稿、校样及逐纸实印。装订端领到固定交件后，可在印务端停机期间完成配纸并查回成册清单。

## 运行

需要 Python 3.11 和标准库。从项目根目录运行。完整回归使用平台提供的入口，演示会在临时目录中启动两个 HTTP 服务和各自的 SQLite 数据库。

```sh
python3 -B check_project.py
python3 -B -m tests.test_workday
```

手动运行时，分别在两个终端启动服务，数据库文件路径由操作员指定。

```sh
python3 -B -m press.service press.sqlite --port 8101
python3 -B -m bindery.service bindery.sqlite --port 8102
```

默认监听 `127.0.0.1`。重启时使用原数据库路径。印务端初始化只补缺失的默认纸型键，保留已有值，定稿始终使用冻结时的纸型快照。`samples/profiles.json` 是内置纸型，`samples/workday.json` 是含勘误和实际印成位置的八页演示输入。

## 一天的工作

1. 编辑为每页登记页号和名称，提交具名修订。
2. 编辑按修订 ID 的阅读顺序冻结定稿。勘误使用新修订和新定稿号。
3. 印务员按定稿号读取校样，核对槽位、双面页位和折线。
4. 印务员建纸批，按纸号登记实际印成的内容和位置。发现废纸可在保留台账的同时标废。
5. 印务员按目标定稿和纸批发行装订单，保存当时的校样和可交接纸张事实。
6. 装订员将装订单的完整响应交给本地装订端领单，记下实收号。此后可以停止印务端。
7. 装订员按现场能装夹的方向和当前手边的候选纸号，逐槽为副本配纸。
8. 装订员在配齐后请求完工，用副本号核对最终实印纸号和方向。

## 印务 HTTP

下表列出 JSON 对象的字段。ID 由调用方提供，使用 1–64 个 ASCII 字母、数字、点、下划线或连字符，首字符为字母或数字。所有成功请求返回 `200`。下面的路径参数用实际 ID 替换。

| 请求 | 请求字段 | 成功响应 |
| --- | --- | --- |
| `POST /pages` | `page_id`, `name` | 页号和名称 |
| `GET /pages/{page_id}` | 无 | 原页号和名称 |
| `POST /revisions` | `page_id`, `revision_id`, `content` | 页号、修订号和内容 |
| `GET /revisions/{revision_id}` | 无 | 固定修订 |
| `POST /editions` | `edition_id`, `profile_id`, `revisions`（有序修订号数组） | 定稿、纸型快照和有序修订 |
| `GET /editions/{edition_id}` | 无 | 固定定稿 |
| `GET /proofs/{edition_id}` | 无 | 定稿、纸型、纸幅及 `slots` 数组 |
| `POST /runs` | `batch_id`, `width`, `height` | 固定纸批及纸幅 |
| `POST /sheets` | `batch_id`, `paper_id`, `source_edition`, `impression` | `record_id`、原批、纸号、原版及规范化实印 |
| `POST /spoilage` | `batch_id`, `paper_id` | 记录号、原批、纸号及 `spoiled: true` |
| `POST /orders` | `order_id`, `edition_id`, `batch_id`，可选布尔 `recallable` | 装订单及固定交件（受控单的 `delivery` 带 `recallable: true`） |
| `GET /orders/{order_id}` | 无 | 同号原交件 |
| `POST /recalls` | `recall_id`, `batch_id`, `paper_id`, `record_id` | 原召回件；每份实印只立一单 |
| `GET /recalls/{recall_id}` | 无 | `notice`、`state`、`result`，待结 `202`、已成 `200` |
| `POST /recall-results` | 装订台结案件（`notice`、`policy`、`delivered`、`returned`） | 已入账的结案件 |

定稿页数向上补至 4 的倍数 N。外至内依次为 `S1`、`S2` 等，令 k 从零起。每槽正面左、右页位为 N−2k、1+2k，背面为 2+2k、N−1−2k。末尾补位记录为保留标记 `BLANK`。实印两面各需两个显式页位，真正的空白使用该标记，省略面或页位是无效实况。

校样每槽包含 `slot_id`, `front`, `back`, `fold`。`impression` 包含 `width`, `height`, `front`, `back`, `fold`。纸幅须与登记纸批相同。一个面是两个 `{"page":"r1","rect":[10,20,70,80]}` 形状的对象。`page` 是实际印出的修订标记或 `BLANK`，`rect` 为两角的毫米坐标。`fold` 形如 `{"start":[100,0],"end":[100,100]}`。同一纸坐标原点在左下，正背面身份固定。矩形两角、面内页位和折线端点都可逆序提交，按规范化后的整数几何比较。纸张实况可与校样不同，原版只用于追溯。

发单响应含 `order_id`, `version`, `edition_id`, `batch_id`, `delivery`。版本为整数 `1`。`delivery` 重复这四个绑定字段，并携带 `proof`, `members`, `sheets`。成员是纸号数组，逐纸记录包含 `record_id`, `paper_id`, `batch_id`, `source_edition`, `impression`。订单快照只交接发行时完整且未报废的纸，空成员清单也是有效交件。追加实印或报废会影响后续新单，已发单可按原号重读。发现已交接的实物损坏时，现场可从当次候选中去掉该纸。使用原订单号、同一定稿和原批重复发行会返回原交件。

## 装订 HTTP

| 请求 | 请求字段 | 成功响应 |
| --- | --- | --- |
| `POST /receipts` | 印务端装订单的完整响应对象 | `receipt_id` |
| `GET /receipts/{receipt_id}` | 无 | 实收号和保存的 `delivery` |
| `POST /placements` | 整数 `receipt_id`, `copy_id`, `slot_id`, `candidates`, `directions` | `copy_id`, `slot_id`, `paper_id`, `direction` |
| `GET /copies/{copy_id}` | 无 | 副本绑定、必需槽、完工标志及已有配纸 |
| `POST /copies/{copy_id}/finish` | 空对象或无请求体 | `copy_id` 和固定 `placements` |
| `GET /completions/{copy_id}` | 无 | 同一固定完工清单 |
| `POST /releases` | `release_id`, `copy_id`, `action`（`take`/`deliver`/`return`） | 含 `release_id`、`copy_id`、`action` 的原执 |
| `GET /releases/{release_id}` | 无 | `release_id`、`copy_id`、`state`、`take`、`terminal` |
| `POST /recall-notices` | 印务原召回件 | 同一原召回件 |
| `GET /recalls/{recall_id}` | 无 | `notice`、`state`、`result`，待结 `202`、已成 `200` |

交件必须有一致的订单、定稿号、校样、成员清单和逐纸完整事实。重领相同交件返回原实收号。副本在首次成功配纸时绑定该实收，直至完工保持该绑定。

`directions` 是含 `normal`（正装）、`rotated`（倒装）中一项或两项的非空数组。倒装把每点 `(x,y)` 变为 `(width−x,height−y)`。正背和折线必须在同一次变换后同时与目标精确相合。`candidates` 按现场给出的顺序检查，未知或不在本实收的纸号当作不可用。空候选也返回缺纸。单张纸两向均可时优先正装，方向数组的排列不改变优先级。装订库内一个纸号最多配入一个槽。可用候选存在时会跳过已占用纸。完工须配齐所有必需槽，按槽的数值顺序固定清单，可重试和重读。

错误响应为 `{"error":"错误码"}`。`400` 表示请求无效或交件结构不一致（`invalid_request`、`invalid_delivery`）。`404` 用于找不到对象的请求，如 `unknown_page`、`unknown_revision`、`unknown_profile`、`unknown_edition`、`unknown_batch`、`unknown_order`、`unknown_receipt`、`unknown_slot`、`unknown_copy`、`unknown_release`、`unknown_recall` 或 `no_completion`。`409` 用于同号冲突、纸已占用、缺纸、槽已配、副本已完工或尚未配齐。常见错误码为 `sheet_conflict`、`receipt_conflict`、`copy_receipt_conflict`、`shortage`、`paper_used`、`slot_taken`、`copy_complete` 和 `incomplete_copy`。交书与召回另用 `release_conflict`（动作失格、在途再取、已交再取或同号换册）、`recall_blocked`（受控册实用纸已被召回，禁止新开取册，或 `return-required` 口径下禁止实交）和 `recall_conflict`（召回身份冲突、一单多立或结案件冲突）。待结召回按 `202` 返回，不是终局。失败请求不改变既有实收、配纸和完工记录。
