"""Modal export setup. No model mutation, file export or IFC study inside the window."""

import os
from pyrevit import forms
from System.Windows.Input import Cursors
from .core import text
from .export_options import default_filename, export_destination, parameter_matches, selection_error


class ParameterRow(forms.TemplateListItem):
    def __init__(self, spec, checked, source_names):
        forms.TemplateListItem.__init__(self, spec, checked=checked)
        self.source_names = source_names

    @property
    def name(self):
        return self.item["name"]

    @property
    def detail(self):
        scope = "Exemplar" if self.item["scope"] == "instance" else "Typ"
        source = self.source_names.get(self.item.get("document_key"), "Modelluebergreifend")
        return u"{0} | {1} | {2}:{3}".format(scope, source, self.item["kind"], self.item["value"])


class ExportWindow(forms.WPFWindow):
    def __init__(self, views, loader, folder, selected_keys=()):
        self.ready = False
        self.response = None
        self.loader = loader
        self.rows = []
        self.filtered = []
        self.selected_keys = set(selected_keys)
        self.collected = None
        self.loaded_view = None
        self.source_names = {}
        forms.WPFWindow.__init__(self, os.path.join(os.path.dirname(__file__), "export_window.xaml"))
        self.view_combo.ItemsSource = views
        self.view_combo.SelectedIndex = 0
        self.folder_box.Text = folder
        self.filename_box.Text = default_filename(views[0].name)
        self.ready = True
        self.view_summary.Text = "Ansicht einlesen, um Bauteile und verfuegbare Parameter anzuzeigen."
        self.update_state()

    def view_changed(self, sender, args):
        if not self.ready:
            return
        if self.loaded_view is not None:
            self.view_summary.Text = "Ansicht gewechselt. Bitte die gewaehlte Ansicht neu einlesen."
        self.update_state()

    def load_view(self, sender, args):
        if not self.ready or self.view_combo.SelectedItem is None:
            return
        self.selected_keys.update(row.item["key"] for row in self.rows if row.checked)
        self.selected_keys.difference_update(row.item["key"] for row in self.rows if not row.checked)
        self.loaded_view, self.collected = None, None
        self.rows, self.filtered = [], []
        self.parameter_list.ItemsSource = []
        self.Cursor = Cursors.Wait
        self.load_button.IsEnabled = False
        try:
            choice = self.view_combo.SelectedItem
            collected, catalog = self.loader(choice.item)
            candidates, manifest = collected
            self.collected, self.loaded_view = collected, choice.item
            self.source_names = dict((s["key"], s["title"]) for s in manifest["sources"])
            self.rows = [ParameterRow(p, p["key"] in self.selected_keys, self.source_names) for p in catalog]
            linked = sum(bool(c["link_path"]) for c in candidates)
            section = "aktiv" if manifest["view"]["section_box_active"] else "inaktiv"
            self.view_summary.Text = (u"{0} Bauteile, davon {1} aus Links. 3D-Schnittbereich {2}. "
                                      u"Bauteile werden ganz exportiert, nicht am Schnittbereich abgeschnitten.").format(len(candidates), linked, section)
            self.filter_changed(None, None)
        except Exception as exc:
            self.view_summary.Text = u"Ansicht konnte nicht eingelesen werden: {0}".format(text(exc))
        finally:
            self.Cursor = Cursors.Arrow
            self.load_button.IsEnabled = True
            self.update_state()

    def filter_changed(self, sender, args):
        if not self.ready:
            return
        scope = ("all", "instance", "type")[max(0, self.scope_combo.SelectedIndex)]
        self.filtered = [r for r in self.rows if parameter_matches(r.item, self.search_box.Text, scope, self.source_names)]
        self.parameter_list.ItemsSource = self.filtered
        self.update_state()

    def parameter_clicked(self, sender, args):
        self.update_state()

    def select_filtered(self, sender, args):
        for row in self.filtered:
            row.checked = True
        self.update_state()

    def clear_filtered(self, sender, args):
        for row in self.filtered:
            row.checked = False
        self.update_state()

    def destination_changed(self, sender, args):
        if self.ready:
            self.update_state()

    def browse_folder(self, sender, args):
        directory = forms.pick_folder(title="DGN-Zielordner", owner=self, init_dir=self.folder_box.Text)
        if directory:
            self.folder_box.Text = directory

    def get_error(self):
        choice = self.view_combo.SelectedItem
        if not self.collected or choice is None or choice.item != self.loaded_view:
            return "Bitte zuerst die gewaehlte Ansicht einlesen."
        candidates, manifest = self.collected
        errors = [i["message"] for i in manifest["issues"] if i["severity"] == "error"]
        if errors:
            return "Ansicht unvollstaendig: " + text(errors[0])
        message = selection_error(len(candidates), sum(bool(r.checked) for r in self.rows))
        if message:
            return message
        try:
            export_destination(self.folder_box.Text, self.filename_box.Text)
        except ValueError as exc:
            return text(exc)
        return None

    def update_state(self):
        if not self.ready:
            return
        count = sum(bool(r.checked) for r in self.rows)
        self.selection_summary.Text = u"{0} ausgewaehlt / {1} verfuegbar | {2} Suchtreffer. Auswahl bleibt beim Filtern erhalten.".format(count, len(self.rows), len(self.filtered))
        error = self.get_error()
        self.status_text.Text = error or "Bereit. Bauteilkennungen und Connector-Daten werden immer mitgenommen."
        self.export_button.IsEnabled = error is None

    def accept(self, sender, args):
        self.update_state()
        if self.get_error():
            return
        self.response = {"view": self.loaded_view, "collected": self.collected,
                         "selectors": [dict(r.item) for r in self.rows if r.checked],
                         "destination": export_destination(self.folder_box.Text, self.filename_box.Text)}
        self.Close()

    def cancel(self, sender, args):
        self.response = None
        self.Close()
