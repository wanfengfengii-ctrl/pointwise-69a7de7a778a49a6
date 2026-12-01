# 展册交书与实印召回

印务和装订各使用自己的 SQLite 库。值班员可以转交两端的原响应对象，传递允许延迟或重复。两端沿用本地信任边界。取册、实交和归还以装订台办成的对应动作为准。每次动作的答复可以在实际办成之后遗失。

## 受控装订单

印务的 `POST /orders` 可带布尔字段 `recallable`。省略或传 `false` 按普通订单办理。传 `true` 时，原交件的 `delivery` 带固定的 `recallable: true`。其余绑定与版本沿用原格式。旧交件中缺少该字段表示普通订单。订单号相同且参数一致时，办单与查询均可原样领取。用同号改动受控属性返回 `409`。装订台沿用 `POST /receipts` 接收完整交件。

受控册沿原入口配纸和完工。召回作用于交书资格，原实收、配纸和完工清单可继续按旧接口办理和查询。

## 装订台交书

`POST /releases` 接受 `release_id`、`copy_id` 和 `action`。只有已完工的受控册可办理。三个动作如下。

| action | 现场动作 |
| --- | --- |
| `take` | 递交员从备交处取册。本册自此有一笔在途交书。 |
| `deliver` | 按这笔取册将册交到领取人手中。 |
| `return` | 按这笔取册把册实际退回备交处。 |

`deliver` 和 `return` 沿用成功 `take` 的 `release_id`，两者只能成其一。归还后，仍可交书的册可另号取册。已经交出的册不可再取。成功响应是含 `release_id`、`copy_id`、`action` 的原执。例如 `{"release_id":"L","copy_id":"book","action":"take"}`。任一成功动作按原号原册重投时可领取该动作原执，包括终局后重投 `take` 或召回后重投已经成功的 `deliver`。用该号指定另一册返回 `409`。一个被拒的动作不留下实作。

`GET /releases/{release_id}` 返回 `release_id`、`copy_id`、`state`、`take`、`terminal`。`state` 为 `taken`、`delivered` 或 `returned`，`take` 为取册原执，`terminal` 是实交或归还原执，在途时为 `null`。

## 召回与结案

1. 印务接受 `POST /recalls`，请求与成功返回的原召回件都含 `recall_id`、`batch_id`、`paper_id`、`record_id`。`record_id` 是正整数。三项实印身份须对应印务台账上的同一完整实印，已标废的实印也可召回。每份实印只立一单。
2. 值班员把印务原召回件送到装订台 `POST /recall-notices`。成功返回同一原召回件。召回可以早于关联交件抵达。收件生效后，实用纸中含该原件的受控册都禁止新开取册，之后才领单或配完的册也适用。候选含 Y、实际用 Z 的册照常交书。
3. 对召回生效时尚在途的受影响册，服务统一公开 `return-required` 或 `allow-in-flight`。采用 `return-required` 时，只能用该任次归还，归还前继续待结。采用 `allow-in-flight` 时，可用该任次实交或归还。已经实交的结果可照常查回。归还和实交均须有实际动作的原执。
4. 结案件含 `notice`、`policy`、`delivered`、`returned`。`notice` 是完整原召回件，`policy` 是所用口径。`delivered` 列出使用被召回实印的受控册的实交原执，含召回前已经办成的实交。`returned` 列出受影响且在召回生效时仍在途的取册任次的归还原执。两组字段均为数组，没有对应原执时为空。装订台封住该原件涉及的后续取册，且受影响的在途都已结清后，才可交出固定的结案件。
5. 印务的 `POST /recall-results` 接收装订台结案件。只有对应印务的原召回及原实印才可入账，成功返回已入账的结案件。重复送达可复领原结果。错绑或同一召回已有不同结案件时返回 `409`，原状态保持原样。

两端 `GET /recalls/{recall_id}` 均返回 `notice`、`state`、`result`。本端待结时为 `202`、`pending` 和 `result: null`。本端已成时为 `200`、`settled` 和固定结案件。按号查询可核对本站所知事实。两端重开后仍可按原号续办或复领。格式无效返回 `400`，未知引用返回 `404`，身份冲突或动作失格返回 `409`。装订台初次接收有效召回时，尚无本地用纸记录也可收件。

## 工作日试办

`recall_workday.RecallWorkday` 沿用原工作日样例，多印一张合格内张 Q2。`issue_pair(recallable=True)` 可准备两张列有相同候选的受控订单 `before`、`late`。`complete_book` 可分别装成用 Y、Q 的 `book` 和用 Z、Q2 的 `control`。从订单中 Y 的实印条目读取 `record_id`。在一套库中先取 `book` 再送召回，查待结，按公布口径办理在途动作。停印务后可在装订台用 Z 交出 `control`。

另起一套库，可把召回先送到未领单的装订台，再领先前已冻结的 `late`，沿原路径配完 Y 册并查得完工，首次取册须被拒。验证失答时可忽略已办成动作的返回，重开原库，再凭原参数重投并核对首执。

## 运行

两端各自启动和重开仍使用 README 中的入口。运行清单 `.pointwise-runtime.json` 的 `start` 同时启动两端供本机联调，使用指定端口访问印务，`GET /ready` 返回装订端的 `bindery_port`。两端各用 `.pointwise-workroom` 中的一个数据库。`verify` 运行原完整回归，`demo` 使用独立临时库按实际配纸输出两册的完工清单。功能完成后，可沿同一业务材料核验召回联动和演示实交或归还。核验失败应以非零退出。
