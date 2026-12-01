import argparse
import json
from pathlib import Path
from threading import Thread

from bindery.releases import ALLOW_IN_FLIGHT, DEFAULT_POLICY, RETURN_REQUIRED
from bindery.service import serve_bindery
from press.service import serve_press
from tests.workroom import Station, StationTests


class RecallWorkday(StationTests):
    def issue_pair(self, *, recallable=False):
        self.day_order()
        inner = next(paper for paper in self.sample["papers"] if paper["paper_id"] == "Q")
        impression = self.impression(inner["front"], inner["back"])
        self.ok(self.press, "/sheets", self.sheet("Q2", impression, inner["source_edition"]))
        orders = []
        for order_id in ("before", "late"):
            body = {"order_id": order_id, "edition_id": "E2", "batch_id": "day"}
            if recallable:
                body["recallable"] = True
            orders.append(self.ok(self.press, "/orders", body))
        return tuple(orders)

    def complete_book(self, order, copy_id, outer, inner, direction):
        receipt_id = self.receive(order)
        for slot, paper, orient in (("S1", outer, direction), ("S2", inner, "normal")):
            status, response = self.place(receipt_id, copy_id, slot, [paper], [orient])
            self.assertEqual((status, response), (200, {
                "copy_id": copy_id, "slot_id": slot, "paper_id": paper, "direction": orient,
            }))
        return self.ok(self.bindery, f"/copies/{copy_id}/finish", {})

    def y_record(self, order):
        return next(sheet["record_id"] for sheet in order["delivery"]["sheets"]
                    if sheet["paper_id"] == "Y")

    def release(self, release_id, copy_id, action):
        return self.bindery.request("/releases", {"release_id": release_id, "copy_id": copy_id,
                                                  "action": action})

    def take(self, release_id, copy_id):
        return self.ok(self.bindery, "/releases",
                       {"release_id": release_id, "copy_id": copy_id, "action": "take"})

    def recall(self, order, recall_id="RC1"):
        notice = {"recall_id": recall_id, "batch_id": "day", "paper_id": "Y",
                  "record_id": self.y_record(order)}
        self.ok(self.press, "/recalls", notice)
        self.ok(self.bindery, "/recall-notices", notice)
        return notice

    def bindery_recall_view(self, notice):
        status, view = self.bindery.request(f"/recalls/{notice['recall_id']}")
        self.assertEqual(status, 202)
        self.assertEqual(view, {"notice": notice, "state": "pending", "result": None})
        return view

    def settle(self, notice):
        status, view = self.bindery.request(f"/recalls/{notice['recall_id']}")
        self.assertEqual(status, 200)
        self.assertEqual(view["state"], "settled")
        closure = view["result"]
        self.assertEqual(self.ok(self.press, "/recall-results", closure), closure)
        self.assertEqual(self.press.request(f"/recalls/{notice['recall_id']}"),
                         (200, {"notice": notice, "state": "settled", "result": closure}))
        return closure

    def test_shared_order_material(self):
        before, late = self.issue_pair()
        members = before["delivery"]["members"]
        self.assertEqual(members, late["delivery"]["members"])
        self.assertTrue({"Y", "Z"}.issubset(members))
        self.press.stop()
        book = self.complete_book(before, "book", "Y", "Q", "rotated")
        control = self.complete_book(late, "control", "Z", "Q2", "normal")
        self.restart_bindery()
        for result in (book, control):
            copy_id = result["copy_id"]
            self.assertEqual(self.ok(self.bindery, f"/completions/{copy_id}"), result)
        print(json.dumps({"members": members, "completed": [book, control]}, ensure_ascii=False))

    def test_recallable_order_flag(self):
        before, late = self.issue_pair(recallable=True)
        for order in (before, late):
            self.assertEqual(order["delivery"]["recallable"], True)
            self.assertEqual(self.ok(self.press, f"/orders/{order['order_id']}"), order)
        # 用同号改动受控属性返回 409，同参重投原样领取。
        self.assertEqual(self.press.request("/orders",
                                            {"order_id": "before", "edition_id": "E2",
                                             "batch_id": "day"}),
                         (409, {"error": "order_conflict"}))
        self.assertEqual(self.ok(self.press, "/orders",
                                 {"order_id": "before", "edition_id": "E2", "batch_id": "day",
                                  "recallable": True}), before)
        # 普通订单省略该字段，旧交件保持原格式。
        plain = self.ok(self.press, "/orders",
                        {"order_id": "plain", "edition_id": "E2", "batch_id": "day",
                         "recallable": False})
        self.assertNotIn("recallable", plain["delivery"])
        receipt = self.receive(plain)
        self.assertEqual(self.ok(self.bindery, f"/receipts/{receipt}")["delivery"],
                         plain["delivery"])
        receipt_id = self.receive(before)
        self.assertEqual(self.ok(self.bindery, f"/receipts/{receipt_id}")["delivery"],
                         before["delivery"])

    def test_normal_orders_keep_original_flow(self):
        before, _ = self.issue_pair()
        self.assertNotIn("recallable", before["delivery"])
        self.complete_book(before, "book", "Y", "Q", "rotated")
        # 普通订单的册即使完工也不能办理交书动作。
        self.assertEqual(self.release("N1", "book", "take"),
                         (409, {"error": "release_conflict"}))
        # 原完工查询照常。
        self.assertIn("placements", self.ok(self.bindery, "/completions/book"))

    def test_only_completed_controlled_copies_release(self):
        before, _ = self.issue_pair(recallable=True)
        receipt = self.receive(before)
        # 尚未完工不能取册。
        self.place(receipt, "half", "S1", ["Z"], ["normal"])
        self.assertEqual(self.release("H1", "half", "take"),
                         (409, {"error": "incomplete_copy"}))
        self.complete_book(before, "book", "Y", "Q", "rotated")
        self.assertEqual(self.take("L1", "book"),
                         {"release_id": "L1", "copy_id": "book", "action": "take"})
        # 在途册不能再取。
        self.assertEqual(self.release("L2", "book", "take"),
                         (409, {"error": "release_conflict"}))
        self.assertEqual(self.ok(self.bindery, "/releases/L1"),
                         {"release_id": "L1", "copy_id": "book", "state": "taken",
                          "take": {"release_id": "L1", "copy_id": "book", "action": "take"},
                          "terminal": None})
        # deliver/return 只能成其一。
        self.assertEqual(self.release("L1", "book", "deliver"),
                         (200, {"release_id": "L1", "copy_id": "book", "action": "deliver"}))
        self.assertEqual(self.release("L1", "book", "return"),
                         (409, {"error": "release_conflict"}))
        # 已经交出的册不可再取；同号指定另一册 409。
        self.assertEqual(self.release("L3", "book", "take"),
                         (409, {"error": "release_conflict"}))
        self.assertEqual(self.release("L1", "other", "take"),
                         (409, {"error": "release_conflict"}))
        # 重投成功动作领取原执，重开后仍可复领。
        self.restart_bindery()
        self.assertEqual(self.release("L1", "book", "take"),
                         (200, {"release_id": "L1", "copy_id": "book", "action": "take"}))
        self.assertEqual(self.release("L1", "book", "deliver"),
                         (200, {"release_id": "L1", "copy_id": "book", "action": "deliver"}))
        view = self.ok(self.bindery, "/releases/L1")
        self.assertEqual(view["state"], "delivered")
        self.assertEqual(view["terminal"],
                         {"release_id": "L1", "copy_id": "book", "action": "deliver"})

    def test_return_required_in_flight_policy(self):
        self.bindery.stop()
        self.bindery = self.enterContext(
            Station(lambda path: serve_bindery(path, policy=RETURN_REQUIRED), self.bindery_db))
        before, late = self.issue_pair(recallable=True)
        self.complete_book(before, "book", "Y", "Q", "rotated")
        self.take("L1", "book")
        notice = self.recall(before)
        self.bindery_recall_view(notice)
        # return-required：实交资格被撤销，只能用该任次归还。
        self.assertEqual(self.release("L1", "book", "deliver"),
                         (409, {"error": "recall_blocked"}))
        self.assertEqual(self.release("L1", "book", "return"),
                         (200, {"release_id": "L1", "copy_id": "book", "action": "return"}))
        # 归还后仍受召回阻断，不能再取。
        self.assertEqual(self.release("L2", "book", "take"),
                         (409, {"error": "recall_blocked"}))
        # 用别纸的同批册可离线交书。
        self.press.stop()
        self.complete_book(late, "control", "Z", "Q2", "normal")
        self.assertEqual(self.take("C1", "control"),
                         {"release_id": "C1", "copy_id": "control", "action": "take"})
        self.assertEqual(self.release("C1", "control", "deliver"),
                         (200, {"release_id": "C1", "copy_id": "control",
                                "action": "deliver"}))
        self.restart_press()
        closure = self.settle(notice)
        self.assertEqual(closure["policy"], RETURN_REQUIRED)
        self.assertEqual(closure["delivered"], [])
        self.assertEqual(closure["returned"],
                         [{"release_id": "L1", "copy_id": "book", "action": "return"}])

    def test_allow_in_flight_policy_and_delivered_closure(self):
        self.assertEqual(DEFAULT_POLICY, ALLOW_IN_FLIGHT)
        before, late = self.issue_pair(recallable=True)
        # book 用被召回的 Y；control 用别纸 Z。
        self.complete_book(before, "book", "Y", "Q", "rotated")
        self.complete_book(late, "control", "Z", "Q2", "normal")
        # 召回时 book 正在途，control 也在途但不受影响。
        self.take("D1", "book")
        self.take("D2", "control")
        notice = self.recall(before)
        self.bindery_recall_view(notice)
        # 受影响在途册可继续实交或归还，这里选择实交；别纸册不受影响。
        self.assertEqual(self.release("D1", "book", "deliver"),
                         (200, {"release_id": "D1", "copy_id": "book", "action": "deliver"}))
        self.assertEqual(self.release("D2", "control", "deliver"),
                         (200, {"release_id": "D2", "copy_id": "control",
                                "action": "deliver"}))
        # 已实交的册不能再取（先于召回规则生效）。
        self.assertEqual(self.release("D3", "book", "take"),
                         (409, {"error": "release_conflict"}))
        closure = self.settle(notice)
        self.assertEqual(closure["policy"], ALLOW_IN_FLIGHT)
        self.assertEqual(closure["delivered"],
                         [{"release_id": "D1", "copy_id": "book", "action": "deliver"}])
        self.assertEqual(closure["returned"], [])
        # 结案件重复送达复领原结果，改参 409。
        self.assertEqual(self.ok(self.press, "/recall-results", closure), closure)
        changed = json.loads(json.dumps(closure))
        changed["policy"] = RETURN_REQUIRED
        self.assertEqual(self.press.request("/recall-results", changed),
                         (409, {"error": "recall_conflict"}))

    def test_allow_in_flight_return_branch(self):
        before, _ = self.issue_pair(recallable=True)
        self.complete_book(before, "book", "Y", "Q", "rotated")
        self.take("D1", "book")
        notice = self.recall(before)
        self.bindery_recall_view(notice)
        # allow-in-flight 口径下也可选择归还。
        self.assertEqual(self.release("D1", "book", "return"),
                         (200, {"release_id": "D1", "copy_id": "book", "action": "return"}))
        closure = self.settle(notice)
        self.assertEqual(closure["delivered"], [])
        self.assertEqual(closure["returned"],
                         [{"release_id": "D1", "copy_id": "book", "action": "return"}])

    def test_late_receipt_covered_by_earlier_notice(self):
        before, late = self.issue_pair(recallable=True)
        # 召回先送到尚未领 late 单的装订台。
        notice = self.recall(before)
        receipt = self.receive(late)
        self.place(receipt, "latebook", "S1", ["Y"], ["rotated"])
        self.place(receipt, "latebook", "S2", ["Q2"], ["normal"])
        self.ok(self.bindery, "/copies/latebook/finish", {})
        # 沿原路径配完 Y 册并查得完工，但首次取册须被拒。
        self.assertIn("placements", self.ok(self.bindery, "/completions/latebook"))
        self.assertEqual(self.release("L9", "latebook", "take"),
                         (409, {"error": "recall_blocked"}))
        # 同批用 Z 的册不受影响。
        self.complete_book(before, "control", "Z", "Q", "normal")
        self.assertEqual(self.take("C9", "control"),
                         {"release_id": "C9", "copy_id": "control", "action": "take"})
        self.assertEqual(self.release("C9", "control", "return"),
                         (200, {"release_id": "C9", "copy_id": "control", "action": "return"}))
        closure = self.settle(notice)
        self.assertEqual(closure["delivered"], [])
        self.assertEqual(closure["returned"], [])

    def test_press_recall_rules(self):
        before, _ = self.issue_pair(recallable=True)
        record_id = self.y_record(before)
        good = {"recall_id": "RC1", "batch_id": "day", "paper_id": "Y", "record_id": record_id}
        self.assertEqual(self.ok(self.press, "/recalls", good), good)
        # 同号改参 409；同参重投复领。
        bad = dict(good, record_id=record_id + 1)
        self.assertEqual(self.press.request("/recalls", bad),
                         (409, {"error": "recall_conflict"}))
        self.assertEqual(self.ok(self.press, "/recalls", good), good)
        # 每份实印只立一单。
        second = dict(good, recall_id="RC2")
        self.assertEqual(self.press.request("/recalls", second),
                         (409, {"error": "recall_conflict"}))
        # 身份对不上台账。
        wrong_batch = {"recall_id": "RC3", "batch_id": "nope", "paper_id": "Y",
                       "record_id": record_id}
        self.assertEqual(self.press.request("/recalls", wrong_batch),
                         (409, {"error": "recall_conflict"}))
        self.assertEqual(self.press.request("/recalls",
                                           {"recall_id": "RC4", "batch_id": "day",
                                            "paper_id": "Z", "record_id": record_id}),
                         (409, {"error": "recall_conflict"}))
        self.assertEqual(self.press.request("/recalls",
                                           {"recall_id": "RC5", "batch_id": "day",
                                            "paper_id": "missing", "record_id": record_id}),
                         (404, {"error": "unknown_paper"}))
        # 待结返回 202，未知引用 404，格式无效 400。
        self.assertEqual(self.press.request("/recalls/RC1"),
                         (202, {"notice": good, "state": "pending", "result": None}))
        self.assertEqual(self.press.request("/recalls/nope"),
                         (404, {"error": "unknown_recall"}))
        self.assertEqual(self.press.request("/recalls", {"recall_id": "x"}),
                         (400, {"error": "invalid_request"}))
        # 装订台尚无本地用纸记录也可收件。
        self.assertEqual(self.bindery.request("/recall-notices", good), (200, good))
        self.assertEqual(self.bindery.request("/recalls/nope"),
                         (404, {"error": "unknown_recall"}))

    def test_replay_after_restart_keeps_first_receipts(self):
        before, _ = self.issue_pair(recallable=True)
        self.complete_book(before, "book", "Y", "Q", "rotated")
        first_take = self.take("L1", "book")
        notice = self.recall(before)
        # 模拟失答：动作实际已办成，只忽略返回；重开两端。
        self.restart_press()
        self.restart_bindery()
        self.assertEqual(self.release("L1", "book", "take"), (200, first_take))
        first_return = {"release_id": "L1", "copy_id": "book", "action": "return"}
        self.assertEqual(self.release("L1", "book", "return"), (200, first_return))
        # 召回通知重投复领原件。
        self.assertEqual(self.ok(self.bindery, "/recall-notices", notice), notice)
        closure = self.settle(notice)
        self.assertEqual(closure["returned"], [first_return])
        # 重投已成功的 deliver 在终局后仍可领原执（该任次实际为归还，故失格 409）。
        self.assertEqual(self.release("L1", "book", "deliver"),
                         (409, {"error": "release_conflict"}))


def serve_pair(host, port, directory):
    directory.mkdir(parents=True, exist_ok=True)
    with serve_press(directory / "press.sqlite", host, port) as printing:
        with serve_bindery(directory / "bindery.sqlite", host, 0) as binding:
            handler = printing.RequestHandlerClass
            bindery_port = binding.server_address[1]

            class PreviewHandler(handler):
                def do_GET(self):
                    if self.path == "/ready":
                        self._send_json(200, {"bindery_port": bindery_port})
                        return
                    super().do_GET()

            printing.RequestHandlerClass = PreviewHandler
            thread = Thread(target=binding.serve_forever, kwargs={"poll_interval": 0.05})
            thread.start()
            try:
                printing.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                binding.shutdown()
                thread.join()


def main():
    parser = argparse.ArgumentParser(description="Start the two booklet workroom stations")
    parser.add_argument("--host", choices=["127.0.0.1"], required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--directory", type=Path, default=Path(".pointwise-workroom"))
    args = parser.parse_args()
    serve_pair(args.host, args.port, args.directory)


if __name__ == "__main__":
    main()
