import argparse
import json
from pathlib import Path
from threading import Thread

from bindery.service import serve_bindery
from press.service import serve_press
from tests.workroom import StationTests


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
