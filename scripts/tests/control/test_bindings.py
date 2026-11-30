from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from control import bindings


def make_doc(**overrides) -> dict:
    document = {
        "schema": bindings.BINDINGS_SCHEMA,
        "app": "objects_probe",
        "business": "对象快照靶子",
        "objects": {
            "probe_screen/probe_panel/probe_button": {
                "alias": "按钮",
                "key": True,
                "bindings": [
                    {
                        "event": "LV_EVENT_CLICKED",
                        "business": "点了要打印 clicked",
                        "effect": "engine.log 多一行",
                        "comments": [
                            {"text": "第一次", "round": 1, "author": "user"}
                        ],
                    }
                ],
            }
        },
    }
    document.update(overrides)
    return document


class BindingValidationTest(unittest.TestCase):
    def test_round_trip_preserves_a_valid_document(self) -> None:
        doc = make_doc()
        self.assertEqual(
            bindings.validate(doc, app="objects_probe"),
            bindings.normalize(doc),
        )

    def test_unknown_fields_are_rejected(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/probe_panel/probe_button"]["extra"] = 1
        with self.assertRaises(bindings.BindingsError):
            bindings.validate(doc, app="objects_probe")

    def test_unknown_binding_field_is_rejected(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/probe_panel/probe_button"]["bindings"][0][
            "state"
        ] = "ok"
        with self.assertRaises(bindings.BindingsError):
            bindings.validate(doc, app="objects_probe")

    def test_app_mismatch_and_bad_names_are_rejected(self) -> None:
        with self.assertRaises(bindings.BindingsError):
            bindings.validate(make_doc(app="other"), app="objects_probe")
        for bad in ("Bad App", "", "../x", "a" * 40):
            with self.subTest(bad=bad):
                with self.assertRaises(bindings.BindingsError):
                    bindings.validate(
                        make_doc(app=bad), app=None, allow_any_app=True
                    )

    def test_path_shape_is_enforced(self) -> None:
        for bad in ("", "/", "a//b", "a/b/", "a\\b", "a/ b"):
            with self.subTest(path=bad):
                doc = make_doc()
                doc["objects"] = {bad: {"bindings": []}}
                with self.assertRaises(bindings.BindingsError):
                    bindings.validate(doc, app="objects_probe")

    def test_over_long_text_is_rejected(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/probe_panel/probe_button"]["bindings"][0][
            "business"
        ] = "x" * 2001
        with self.assertRaises(bindings.BindingsError):
            bindings.validate(doc, app="objects_probe")

    def test_empty_event_is_rejected(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/probe_panel/probe_button"]["bindings"][0][
            "event"
        ] = "  "
        with self.assertRaises(bindings.BindingsError):
            bindings.validate(doc, app="objects_probe")


class BindingStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_missing_file_loads_an_empty_document(self) -> None:
        doc = bindings.load(self.root, "objects_probe")
        self.assertEqual(doc["app"], "objects_probe")
        self.assertEqual(doc["objects"], {})

    def test_save_is_atomic_and_leaves_no_temp_files(self) -> None:
        bindings.save(self.root, make_doc())
        files = sorted(path.name for path in self.root.iterdir())
        self.assertEqual(files, ["objects_probe.json"])
        self.assertEqual(
            bindings.load(self.root, "objects_probe")["objects"].keys(),
            {"probe_screen/probe_panel/probe_button"},
        )

    def test_save_twice_keeps_the_last_document(self) -> None:
        doc = make_doc()
        bindings.save(self.root, doc)
        doc["business"] = "second"
        bindings.save(self.root, doc)
        self.assertEqual(
            bindings.load(self.root, "objects_probe")["business"], "second"
        )

    def test_comment_appends_and_bumps_the_round(self) -> None:
        bindings.save(self.root, make_doc())
        updated = bindings.comment(
            self.root,
            "objects_probe",
            "probe_screen/probe_panel/probe_button",
            "LV_EVENT_CLICKED",
            "第二轮意见",
            round_number=2,
        )
        comments = updated["objects"]["probe_screen/probe_panel/probe_button"][
            "bindings"
        ][0]["comments"]
        self.assertEqual(
            [item["text"] for item in comments], ["第一次", "第二轮意见"]
        )
        self.assertEqual(comments[-1]["round"], 2)
        self.assertEqual(comments[-1]["author"], "user")

    def test_comment_creates_the_binding_when_missing(self) -> None:
        bindings.save(self.root, make_doc())
        updated = bindings.comment(
            self.root,
            "objects_probe",
            "probe_screen/probe_unbound",
            "LV_EVENT_CLICKED",
            "这里没绑定",
        )
        entry = updated["objects"]["probe_screen/probe_unbound"]
        self.assertEqual(entry["bindings"][0]["event"], "LV_EVENT_CLICKED")

    def test_comment_creates_the_file_for_a_new_app(self) -> None:
        updated = bindings.comment(
            self.root, "objects_probe", "a/b", "LV_EVENT_CLICKED", "首次"
        )
        self.assertTrue((self.root / "objects_probe.json").is_file())
        self.assertEqual(
            updated["objects"]["a/b"]["bindings"][0]["comments"][0]["text"],
            "首次",
        )

    def test_comment_rejects_an_invalid_app_name(self) -> None:
        with self.assertRaises(bindings.BindingsError):
            bindings.comment(
                self.root, "Bad App", "a/b", "LV_EVENT_CLICKED", "x"
            )

    def test_snapshot_copies_the_app_file_into_the_session(self) -> None:
        bindings.save(self.root / "bindings", make_doc())
        session = self.root / "session"
        session.mkdir()
        snapshot = bindings.snapshot_session(
            session, bindings_dir=self.root / "bindings", app="objects_probe"
        )
        self.assertIsNotNone(snapshot)
        self.assertEqual(snapshot["app"], "objects_probe")
        stored = json.loads(
            (session / "bindings.json").read_text(encoding="utf-8")
        )
        self.assertIn("snapshot_of", stored)
        self.assertEqual(stored["schema"], bindings.BINDINGS_SCHEMA)

    def test_snapshot_is_skipped_when_the_app_file_is_absent(self) -> None:
        session = self.root / "session"
        session.mkdir()
        self.assertIsNone(
            bindings.snapshot_session(
                session,
                bindings_dir=self.root / "bindings",
                app="objects_probe",
            )
        )


class DescriptionsTest(unittest.TestCase):
    def test_descriptions_are_ai_facing_and_sorted(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/probe_panel/probe_slider"] = {
            "bindings": [
                {
                    "event": "LV_EVENT_VALUE_CHANGED",
                    "business": "拖动要改值",
                    "effect": "",
                    "comments": [],
                }
            ]
        }
        items = bindings.descriptions(doc)
        self.assertEqual(
            [item["path"] for item in items],
            [
                "probe_screen/probe_panel/probe_button",
                "probe_screen/probe_panel/probe_slider",
            ],
        )
        self.assertEqual(
            set(items[0]),
            {"path", "event", "business", "effect", "comments"},
        )
        self.assertEqual(items[0]["comments"], ["第一次"])

    def test_descriptions_skip_empty_entries(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/probe_unbound"] = {"bindings": []}
        self.assertEqual(len(bindings.descriptions(doc)), 1)


class DiffTest(unittest.TestCase):
    def test_diff_reports_app_only_and_session_only_changes(self) -> None:
        app_doc = make_doc(business="app")
        session_doc = make_doc(business="session")
        session_doc["objects"]["probe_screen/probe_unbound"] = {"bindings": []}
        report = bindings.diff(app_doc, session_doc)
        self.assertEqual(
            report["business"], {"app": "app", "session": "session"}
        )
        self.assertNotIn("objects_only_in_app", report)
        self.assertEqual(
            report["objects_only_in_session"], ["probe_screen/probe_unbound"]
        )

    def test_diff_is_empty_for_identical_documents(self) -> None:
        self.assertEqual(bindings.diff(make_doc(), make_doc()), {})

    def test_decorate_marks_stale_anchors_and_missing_events(self) -> None:
        doc = make_doc()
        doc["objects"]["probe_screen/gone"] = {
            "bindings": [{"event": "LV_EVENT_CLICKED", "business": "x"}]
        }
        doc["objects"]["probe_screen/probe_panel/probe_slider"] = {
            "bindings": [{"event": "LV_EVENT_CLICKED", "business": "y"}]
        }
        row = {
            "frame_no": 1,
            "objects": [
                {
                    "i": 0,
                    "parent": -1,
                    "path": "probe_screen",
                    "klass": "lv_obj",
                    "rect": [0, 0, 800, 600],
                    "visible": True,
                    "name": "probe_screen",
                    "text": None,
                    "value": None,
                    "checked": None,
                    "events": [],
                },
                {
                    "i": 1,
                    "parent": 0,
                    "path": "probe_screen/probe_panel/probe_slider",
                    "klass": "lv_slider",
                    "rect": [0, 0, 10, 10],
                    "visible": True,
                    "name": "probe_slider",
                    "text": None,
                    "value": 40,
                    "checked": None,
                    "events": [
                        {
                            "code": 39,
                            "code_name": "LV_EVENT_VALUE_CHANGED",
                            "cb": "0x401000",
                            "user_data": "0x0",
                        }
                    ],
                },
            ],
        }
        decorated = bindings.decorate(doc, row, symbols=None)
        states = {
            (item["path"], item["event"]): item["state"]
            for item in decorated["descriptions"]
        }
        self.assertEqual(
            states[("probe_screen/gone", "LV_EVENT_CLICKED")], "stale_anchor"
        )
        self.assertEqual(
            states[
                ("probe_screen/probe_panel/probe_slider", "LV_EVENT_CLICKED")
            ],
            "event_gone",
        )
        unbound = {item["path"]: item for item in decorated["unbound"]}
        self.assertIn("probe_screen/probe_panel/probe_slider", unbound)

    def test_decorate_uses_symbols_when_available(self) -> None:
        doc = make_doc()
        row = {
            "frame_no": 1,
            "objects": [
                {
                    "i": 0,
                    "parent": -1,
                    "path": "probe_screen/probe_panel/probe_button",
                    "klass": "lv_button",
                    "rect": [0, 0, 10, 10],
                    "visible": True,
                    "name": "probe_button",
                    "text": None,
                    "value": None,
                    "checked": None,
                    "events": [
                        {
                            "code": 10,
                            "code_name": "LV_EVENT_CLICKED",
                            "cb": "0x401000",
                            "user_data": "0x0",
                        }
                    ],
                }
            ],
        }
        decorated = bindings.decorate(
            doc,
            row,
            symbols={"0x401000": ("probe_click_cb", "user/app/x.c:42")},
        )
        item = decorated["descriptions"][0]
        self.assertEqual(item["state"], "ok")
        self.assertEqual(item["actual"]["cb"], "probe_click_cb")
        self.assertEqual(item["actual"]["file"], "user/app/x.c:42")

    def test_random_documents_survive_normalize_validate_round_trip(
        self,
    ) -> None:
        rng = random.Random(20261130)
        for _ in range(100):
            doc = {
                "schema": bindings.BINDINGS_SCHEMA,
                "app": "objects_probe",
                "business": "",
                "objects": {},
            }
            for index in range(rng.randint(0, 4)):
                path = f"screen/n{index}"
                doc["objects"][path] = {
                    "bindings": [
                        {
                            "event": "LV_EVENT_CLICKED",
                            "business": "b" * rng.randint(0, 20),
                            "effect": "e" * rng.randint(0, 20),
                            "comments": [
                                {
                                    "text": "c" * rng.randint(1, 20),
                                    "round": rng.randint(1, 99),
                                    "author": "user",
                                }
                                for _ in range(rng.randint(0, 2))
                            ],
                        }
                    ]
                }
            normalized = bindings.normalize(doc)
            self.assertEqual(
                bindings.validate(normalized, app="objects_probe"), normalized
            )


if __name__ == "__main__":
    unittest.main()
