"""Writes that go through the editor's sagas: a batch must not lose entries, and a result must not
say more than what really happened."""

import asyncio
import unittest
from unittest import mock

from appsmith_mcp import server
from tests.snippet_harness import FakeClient, root_widget


def js(id_, body="export default {\n  a() { return 1; },\n  b() { return 1; }\n}"):
    return {"config": {"id": id_, "name": id_.upper(), "pageId": "p1", "body": body, "actions": [{"name": "a"}, {"name": "b"}]}}


def query(id_):
    return {"config": {"id": id_, "name": id_.upper(), "pageId": "p1"}}


class EditorWriteTests(unittest.TestCase):
    def run_tool(self, tool, *args, wait_ms=None, **seed):
        self.client = FakeClient({"widgets": {"0": root_widget()}, **seed})
        waits = {"SAGA_WAIT_MS": wait_ms, "JS_SAVE_WAIT_MS": wait_ms} if wait_ms else {}
        with mock.patch.multiple(server, client=self.client, ready=True, ensure_ready=mock.AsyncMock(), **waits):
            return asyncio.run(tool(*args))

    def saved(self):
        return {c["id"]: c["body"] for c in self.client.last["savedJs"]}

    def test_two_js_updates_are_both_saved(self):
        new = {i: f"export default {{\n  {i}() {{ return 2; }}\n}}" for i in ("j1", "j2")}
        out = self.run_tool(server.update_js_objects, [{"js_object_id": i, "body": b} for i, b in new.items()],
                            jsActions=[js("j1"), js("j2")])
        self.assertEqual([(r["persisted"], r["functionNames"]) for r in out], [(True, ["j1"]), (True, ["j2"])])
        self.assertEqual(self.saved(), new)

    def test_a_js_save_that_fails_is_not_reported_as_done(self):
        out = self.run_tool(server.update_js_objects, [{"js_object_id": "j1", "body": "export default {}"}],
                            jsActions=[js("j1")], jsSaveFails=["j1"], wait_ms=500)
        self.assertFalse(out[0]["persisted"])
        self.assertIn("save not confirmed", out[0]["error"])

    def test_a_js_update_without_a_body_writes_nothing(self):
        out = self.run_tool(server.update_js_objects, [{"js_object_id": "j1", "bodi": "x"}, {"js_object_id": "j1", "body": " "}],
                            jsActions=[js("j1")])
        self.assertTrue(all("nothing was written" in r["error"] for r in out))
        self.assertEqual(self.client.last["dispatched"], [])

    def test_js_edits_of_one_object_build_on_each_other(self):
        out = self.run_tool(server.patch_js_objects, [
            {"target_id": "j1", "old": "a() { return 1; }", "new": "a() { return 2; }"},
            {"target_id": "j1", "old": "return 1;", "new": "return 3;"},
            {"target_id": "j2", "old": "missing", "new": ""},
            {"target_id": "j2", "old": "return 1;", "new": "return 4;", "replace_all": True},
        ], jsActions=[js("j1"), js("j2")])
        self.assertEqual([r.get("persisted") for r in out], [True, True, None, True])
        self.assertEqual([r.get("replacements") for r in out], [1, 1, None, 2])
        self.assertIn("return 2;", self.saved()["j1"])
        self.assertIn("return 3;", self.saved()["j1"])
        self.assertEqual(self.saved()["j2"].count("return 4;"), 2)

    def test_every_entity_of_a_delete_batch_leaves_the_editor(self):
        seed = {"actions": [query("q1"), query("q2")], "jsActions": [js("j1"), js("j2")],
                "datasources": [{"id": "d1", "name": "D1"}, {"id": "d2", "name": "D2"}]}
        for tool, ids, left in (
            (server.delete_queries, ["q1", "q2"], lambda e: e["actions"]),
            (server.delete_js_objects, ["j1", "j2"], lambda e: e["jsActions"]),
            (server.delete_datasources, ["d1", "d2"], lambda e: e["datasources"]["list"]),
            (server.delete_pages, ["p1"], lambda e: e["pageList"]["pages"]),
        ):
            with self.subTest(tool.__name__):
                out = self.run_tool(tool, ids, **seed)
                self.assertEqual([r.get("deleted") for r in out], [True] * len(ids))
                self.assertEqual(left(self.client.last["entities"]), [])

    def test_a_delete_that_did_not_happen_is_an_error(self):
        out = self.run_tool(server.delete_queries, ["q1", "nope"], actions=[query("q1")], undeletable=["q1"], wait_ms=200)
        self.assertNotIn("deleted", out[0])
        self.assertIn("did not delete", out[0]["error"])
        self.assertIn("not found", out[1]["error"])

    def test_every_page_of_a_batch_is_created(self):
        out = self.run_tool(server.create_pages, ["A", "Taken", "B"], rejectPages=["Taken"], wait_ms=400)
        self.assertEqual([bool(r["pageId"]) for r in out], [True, False, True])
        self.assertIn("did not appear", out[1]["error"])
        self.assertEqual([p["pageName"] for p in self.client.last["entities"]["pageList"]["pages"]], ["Page1", "A", "B"])

    def test_every_widget_of_a_batch_is_renamed(self):
        widgets = {"0": root_widget(["w1", "w2"]), **{i: {"widgetId": i, "widgetName": i.upper(), "type": "TEXT_WIDGET"} for i in ("w1", "w2")}}
        out = self.run_tool(server.rename_widgets, [
            {"widget_id": "w1", "new_name": "first"}, {"widget_id": "w2", "new_name": "second"},
            {"widget_id": "w2", "new_name": "first"}], widgets=widgets, wait_ms=400)
        self.assertEqual([r["appliedName"] for r in out], ["first", "second", "second"])
        self.assertEqual(["error" in r for r in out], [False, False, True])


if __name__ == "__main__":
    unittest.main()
