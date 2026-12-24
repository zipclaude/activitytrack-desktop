# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Flavio Visentin <flavio-activitytrack@infraconsulting.it>
"""A form saves what the user changed in it, and nothing else (activitytrack/activitytrack#199)."""

import os
import tempfile
import unittest
from datetime import date
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QTime  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from activitytrack.session import Session  # noqa: E402
from activitytrack.work import PAUSE, RUNNING, SUSPEND, TRAVEL, StartRequest  # noqa: E402

app = QApplication.instance() or QApplication([])

MIN = 60_000


class FormsTest(unittest.TestCase):
    def setUp(self):
        from activitytrack_desktop.home import Actions
        self.dir = tempfile.TemporaryDirectory()
        self.session = Session(self.dir.name, use_keyring=False)
        self.store = self.session.store
        self.actions = Actions(self.session)
        self.work = self.actions.work
        self.open = []
        for type_, uid, fields in (("company", "acme", {"name": "Acme"}), ("company", "beta", {"name": "Beta"}),
                                   ("client", "lib", {"name": "Biblioteca", "companyUid": "acme"}),
                                   ("client", "bar", {"name": "Bar", "companyUid": "beta"}),
                                   ("role", "dev", {"name": "Tecnico"}), ("tag", "t1", {"name": "Urgente"})):
            self.store.pulled({"type": type_, "uid": uid, "rev": 1, "fields": fields})

    def tearDown(self):
        for w in self.open:
            w.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.store.close()
        self.dir.cleanup()

    def form(self, cls, *args, **kw):
        from activitytrack_desktop import forms
        d = getattr(forms, cls)(self.work, *args, **kw)
        self.open.append(d)
        return d

    def pushed(self):
        """All that waits becomes what the server has."""
        for row in self.store.pending(100):
            c = self.store.change(row)
            self.store.pushed(row, {"status": "applied", "record": {
                "type": c["type"], "uid": c["uid"], "rev": 2, "deleted": c["op"] == "delete",
                "fields": dict(self.store.there(c["type"], c["uid"]), **c.get("fields", {}))}})

    def elsewhere(self, type_, uid, **fields):
        """A change of another device, pulled while the form is open."""
        self.store.pulled({"type": type_, "uid": uid, "rev": 9, "fields": dict(self.store.there(type_, uid), **fields)})

    def changed(self):
        """{uid: the fields that wait to be sent}, without the time of the change."""
        return {c["uid"]: {k: v for k, v in c.get("fields", {}).items() if k != "updatedUtcMs"}
                for c in map(self.store.change, self.store.pending(100))}

    def saved(self, d):
        d.confirm()
        self.assertEqual(d.result(), 1, d.message.text())

    def todo(self):
        uid = self.work.save_todo(None, "Rack", client="lib", role="dev", locality="Trento", tags=["t1"], notes="nota",
                                  due_date=date(2026, 11, 20), due_min=600, plan_date=date(2026, 11, 12), plan_min=540,
                                  duration_min=30, priority=3, refs="INC1")
        self.pushed()
        return uid

    def test_a_to_do_keeps_what_the_form_does_not_show(self):
        uid = self.todo()
        d = self.form("TodoDialog", uid=uid)
        d.title.setText("Rack 2")
        self.saved(d)
        self.assertEqual(self.changed(), {uid: {"activity": "Rack 2"}})
        e = self.work.entry(uid)
        self.assertEqual((e["roleUid"], e["locality"], e["tags"]), ("dev", "Trento", ["t1"]))

    def test_a_to_do_saved_as_it_was_sends_nothing(self):
        self.saved(self.form("TodoDialog", uid=self.todo()))
        self.assertEqual(self.changed(), {})

    def test_a_to_do_changed_elsewhere_while_the_form_is_open(self):
        uid = self.todo()
        d = self.form("TodoDialog", uid=uid)
        self.elsewhere("entry", uid, notes="nuova", planDate="2026-11-13", clientUid="bar", companyUid="beta")
        d.priority.setCurrentIndex(d.priority.findData(5))
        self.saved(d)
        self.assertEqual(self.changed(), {uid: {"priority": 5}})
        # a detail emptied is a change too
        d = self.form("TodoDialog", uid=uid)
        d.due.on.setChecked(False)
        self.saved(d)
        self.assertIsNone(self.work.entry(uid)["dueDate"])

    def test_a_plan_proposed_is_saved(self):
        uid = self.todo()
        self.saved(self.form("TodoDialog", uid=uid, plan=(date(2026, 11, 18), 600, 60)))
        self.assertEqual(self.changed(), {uid: {"planDate": "2026-11-18", "planStartMin": 600, "durationMin": 60}})

    def test_a_client_deleted_or_archived_stays_and_is_not_made_again(self):
        uid = self.todo()
        for change in (dict(deleted=True), dict(fields={"name": "Biblioteca", "companyUid": "acme", "archived": True})):
            self.store.pulled(dict({"type": "client", "uid": "lib", "rev": 9}, **change))
            d = self.form("TodoDialog", uid=uid)
            self.assertEqual((d.client.currentText(), d.client.value()), ("Biblioteca", "lib"))
            d.notes.setPlainText(str(change))
            self.saved(d)
            self.assertEqual(self.work.entry(uid)["clientUid"], "lib")
            self.assertEqual([c["name"] for c in self.work.masters("client")], ["Bar"])

    def test_a_client_deleted_without_a_name_is_not_shown_by_its_uid(self):
        uid = self.todo()
        self.store.db.execute("UPDATE record SET deleted = 1, fields = '{}' WHERE uid = 'lib'")
        d = self.form("TodoDialog", uid=uid)
        self.assertEqual(d.client.currentText(), "")
        d.notes.setPlainText("altra")
        self.saved(d)
        self.assertEqual(self.changed(), {uid: {"notes": "altra"}})

    def entry(self):
        now = self.work.clock()
        uid = self.work.start(StartRequest(client="lib", activity="Rete", role="dev", notes="nota",
                                           start_ms=now - 120 * MIN, end_ms=now - 60 * MIN))
        self.pushed()
        return uid

    def test_an_activity_changed_elsewhere_while_the_form_is_open(self):
        uid = self.entry()
        d = self.form("EntryDialog", uid=uid)
        self.elsewhere("entry", uid, notes="dal telefono", clientUid="bar", companyUid="beta")
        d.locality.setText("Trento")
        self.saved(d)
        self.assertEqual(self.changed(), {uid: {"locality": "Trento"}})

    def test_the_client_of_an_activity_is_changed_with_its_company(self):
        uid = self.entry()
        d = self.form("EntryDialog", uid=uid)
        d.company.set_value("beta")
        d.client.set_value("bar")
        self.saved(d)
        self.assertEqual(self.changed(), {uid: {"clientUid": "bar", "companyUid": "beta"}})

    def test_what_was_typed_stays_when_the_form_is_shown_again(self):
        from activitytrack_desktop import forms
        uid = self.entry()
        shown = []

        def exec_(d):
            shown.append(d)
            if len(shown) == 1:
                d.description.setPlainText("scritta a metà")
                d.client.set_value("Cliente nuovo")
                d.tags.setText("Urgente")
                # the times change under the form
                self.elsewhere("entry", uid, notes="dal telefono")
                return 2
            self.assertEqual(d.notes.toPlainText(), "dal telefono")
            d.confirm()
            return d.result()
        with mock.patch.object(forms.EntryDialog, "exec", exec_):
            self.assertEqual(forms.edit_entry(self.work, uid), 1)
        self.open += shown
        e = self.work.entry(uid)
        self.assertEqual((e["activity"], self.work.name("client", e["clientUid"]), e["tags"], e["notes"]),
                         ("scritta a metà", "Cliente nuovo", ["Urgente"], "dal telefono"))

    def test_a_segment_ended_later_elsewhere(self):
        uid = self.entry()
        (seg,) = self.work.segments(uid)
        d = self.form("SegmentDialog", uid, seg)
        end = seg["endUtcMs"] + 20 * MIN
        self.elsewhere("segment", seg["uid"], endUtcMs=end)
        d.kind.setCurrentIndex(d.kind.findData(TRAVEL))
        self.saved(d)
        self.assertEqual(self.changed()[seg["uid"]], {"kind": TRAVEL})
        self.assertEqual(self.work.segments(uid)[0]["endUtcMs"], end)

    def test_the_notes_of_an_absence_leave_its_days(self):
        uid = self.work.add_absence(date(2026, 11, 12), date(2026, 11, 13), start_min=600, end_min=660, company="acme")
        self.pushed()
        d = self.form("AbsenceDialog", uid=uid)
        d.notes.setPlainText("visita")
        self.saved(d)
        self.assertEqual(self.changed(), {uid: {"notes": "visita"}})
        d = self.form("AbsenceDialog", uid=uid)
        d.end.setTime(QTime(12, 0))
        self.saved(d)
        self.assertEqual([s["endUtcMs"] - s["startUtcMs"] for s in self.work.segments(uid)], [120 * MIN] * 2)

    def test_a_to_do_started_after_a_change_elsewhere(self):
        uid = self.todo()
        d = self.form("QuickEntry", todo=self.store.get("entry", uid))
        self.elsewhere("entry", uid, activity="Rack 3", clientUid="bar", companyUid="beta")
        self.saved(d)
        e = self.work.entry(uid)
        self.assertEqual((e["status"], e["activity"], e["clientUid"]), (RUNNING, "Rack 3", "bar"))

    def test_the_other_fields_keep_the_choices_of_the_quick_entry(self):
        from activitytrack_desktop import forms
        running = self.work.start(StartRequest(client="bar", start_ms=self.work.clock() - 30 * MIN))
        q = self.form("QuickEntry")
        q.description.setPlainText("Rack")
        q.options.travel_mode.setChecked(True)
        q.options.begun.setChecked(True)
        q.options.start.setDateTime(q.options.start.dateTime().addSecs(600))
        q.options.others[running].setCurrentIndex(q.options.others[running].findData("STOP"))
        expected = q.request()
        full = []

        def exec_(d):
            full.append(d)
            d.confirm()
            return d.result()
        with mock.patch.object(forms.EntryDialog, "exec", exec_), \
                mock.patch.object(self.work, "start", return_value="new") as start:
            q.more()
        self.open += full
        ((req,), _kw) = start.call_args
        self.assertEqual((req.mode, req.start_ms, req.others, req.activity),
                         (TRAVEL, expected.start_ms, {running: "STOP"}, "Rack"))
        self.assertNotEqual(req.others[running], SUSPEND)
        self.assertEqual(q.result_uid, "new")

    def test_a_pause_is_not_offered_as_a_change(self):
        # the running stretch: its end is not a detail of the form
        uid = self.work.start(StartRequest(client="bar", start_ms=self.work.clock() - 30 * MIN))
        self.pushed()
        d = self.form("SegmentDialog", uid, self.work.segments(uid)[0])
        self.work.switch(uid, PAUSE)
        self.pushed()
        self.saved(d)
        self.assertEqual(self.changed(), {})


if __name__ == "__main__":
    unittest.main()
