import argparse
import json
import unittest

from tests import ServiceTest, line, sample


class BaselineRehearsal(ServiceTest):
    def test_north_on_existing_routes(self):
        self.open(self.publish(sample("riddle.json")))
        self.start("B")
        self.start("A")
        self.choose("long", "long")
        live = self.send(self.choose("north", "north")["delivery"])
        close = self.post("/close", show_id="show")
        self.post("/seal", show_id="show", seal_id="record")
        self.restart()
        record = self.get("/read", seal_id="record")
        self.assertEqual(live["lines"][0]["text"], "钥匙在北厅")
        self.assertEqual(live["lines"][1]["status"], "ended")
        self.assertEqual(close["through"], 7)
        self.assertEqual(record["lines"][0]["text"], "钥匙在北厅")
        self.assertEqual(record["events"][2]["origin"]["operation_id"], "north")
        print(json.dumps({"screen_events": live["events"], "record_lines": record["lines"]},
                         ensure_ascii=False))


class TailRehearsal(ServiceTest):
    def prepare(self, draft=None):
        self.open(self.publish(sample("riddle.json") if draft is None else draft))
        self.start("B")
        return self.start("A")

    def issue(self, k=1, request_id="preview", expect=200):
        return self.post("/tail", expect, show_id="show", line_id="A", request_id=request_id, k=k)

    def join(self, ticket, expect=200):
        return self.post("/tail/join", expect, show_id="show", tail_id=ticket["tail_id"],
                         request_id="merge")

    def lookup(self, ticket):
        return self.get("/tail", show_id="show", tail_id=ticket["tail_id"])

    def assert_panels(self, snapshot, front, tail):
        a, b = snapshot["lines"]
        self.assertEqual((a["text"], a.get("tail"), a["status"]), (front, tail, "reading"))
        self.assertEqual(b["status"], "queued")

    def test_final_arrives_before_preview(self):
        self.prepare()
        self.choose("long", "long")
        ticket = self.issue()
        final = self.send(self.choose("north", "north")["delivery"])
        self.assertIn(ticket["policy"], ("issue", "display"))
        if ticket["policy"] == "issue":
            self.assert_panels(final, "钥匙在北", None)
            self.assertEqual(self.join(ticket, 202)["missing"], ["tail"])
            self.assert_panels(self.send(ticket["delivery"]), "钥匙在北", "厅")
            self.join(ticket)
            self.assertEqual(self.screen()["lines"][0]["text"], "钥匙在北厅")
        else:
            self.assertEqual(final["lines"][0]["text"], "钥匙在北厅")
            self.assertEqual(final["lines"][1]["status"], "ended")
            self.send(ticket["delivery"], expect=409)
            self.join(ticket, 409)
            self.assertEqual(self.lookup(ticket)["status"], "ineligible")
            self.assertEqual(self.screen(), final)

    def test_preview_arrives_first_and_is_reconciled(self):
        self.prepare()
        self.choose("long", "long")
        ticket = self.issue()
        self.send(ticket["delivery"], station="other", expect=409)
        self.assert_panels(self.send(ticket["delivery"]), "钥匙在", "厅")
        self.assertEqual(self.join(ticket, 202)["missing"], ["final"])
        final = self.send(self.choose("north", "north")["delivery"])
        self.assert_panels(final, "钥匙在北", "厅")
        self.post("/close", 409, show_id="show")
        self.restart()
        self.assertEqual(self.screen(), final)
        receipt = self.join(ticket)
        joined = self.screen()
        self.assertEqual(joined["lines"][0]["text"], "钥匙在北厅")
        self.assertIsNone(joined["lines"][0].get("tail"))
        self.assertEqual(self.send(ticket["delivery"]), joined)
        self.post("/close", show_id="show")
        self.post("/seal", show_id="show", seal_id="record")
        record = self.get("/read", seal_id="record")
        preview, = [e for e in record["events"] if e["kind"] == "tail"]
        merge, = [e for e in record["events"] if e["kind"] == "join"]
        following, = [e for e in record["events"] if (e["line_id"], e["kind"]) == ("B", "start")]
        self.assertEqual((preview["text"], preview["origin"]["tail_id"]), ("厅", ticket["tail_id"]))
        self.assertEqual((merge["text"], merge["origin"]["tail_id"], merge["origin"]["operation_id"]),
                         ("钥匙在北厅", ticket["tail_id"], "north"))
        self.assertLess(merge["seq"], following["seq"])
        additions = [e["text"] for e in record["events"] if (e["line_id"], e["kind"]) == ("A", "append")]
        self.assertEqual(additions, ["钥匙在", "北"])
        self.assertEqual(record["lines"][0]["text"], "钥匙在北厅")
        state = self.lookup(ticket)
        self.assertEqual((state["status"], state["tail_event_seq"], state["join_event_seq"]),
                         ("joined", preview["seq"], merge["seq"]))
        self.restart()
        self.assertEqual(self.issue(), ticket)
        self.issue(k=2, expect=409)
        self.assertEqual(self.join(ticket), receipt)
        self.assertEqual(self.get("/read", seal_id="record"), record)

    def test_room_in_main_panel_changes_with_candidate_lengths(self):
        draft = {"lines": [{"id": "A", "candidates": [
            {"id": "short", "body": "甲乙🎭"}, {"id": "east", "body": "甲乙丙乙🎭"},
            {"id": "west", "body": "甲乙丁乙🎭"}, {"id": "other", "body": "甲戊乙🎭"},
        ], "cues": {"near": ["short", "east", "west"], "longer": ["east", "west"]}}, line("B", "下句")]}
        self.prepare(draft)
        ticket = self.issue(k=2)
        self.assert_panels(self.send(ticket["delivery"]), "甲", "乙🎭")
        near = self.choose("near", "near")["delivery"]
        self.assert_panels(self.send(near), "甲", "乙🎭")
        longer = self.choose("longer", "longer")["delivery"]
        ready = self.send(longer)
        self.assert_panels(ready, "甲乙", "乙🎭")
        self.assertEqual(self.send(near), ready)

    def test_shortest_candidate_cannot_share_a_position(self):
        draft = {"lines": [{"id": "A", "candidates": [
            {"id": "short", "body": "甲乙"}, {"id": "long", "body": "甲乙乙"},
        ]}, line("B", "下句")]}
        before = self.prepare(draft)
        self.issue(k=0, expect=422)
        self.issue(expect=409)
        self.get("/tail", 404, show_id="show", tail_id="missing")
        self.assertEqual(self.screen(), before)


def main():
    parser = argparse.ArgumentParser(description="Rehearse caption bookings and screen delivery")
    parser.add_argument("scenario", choices=["baseline", "feature"])
    args = parser.parse_args()
    case = BaselineRehearsal if args.scenario == "baseline" else TailRehearsal
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
