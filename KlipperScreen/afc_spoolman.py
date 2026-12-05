# Armored Turtle Automated Filament Control
#
# Copyright (C) 2026 Josh Wood
#
# This file may be distributed under the terms of the GNU GPLv3 license.

import logging

from gi.repository import GLib

from panels.spoolman import Panel as SpoolmanPanel


class Panel(SpoolmanPanel):
    """
    KlipperScreen's Spoolman panel, scoped to an AFC lane.
    Spoolman stock panel reads and writes Moonraker's global active spool. This 
    panel extends the stock panel and uses lane assignment with SET_SPOOL_ID
    without setting the global active spool.
    """

    def __init__(self, screen, title, lane=None):
        # Set before the base class, which starts loading spools
        self.lane = lane
        super().__init__(screen, title)

    def get_active_spool(self):
        """
        Highlight the lane's spool, as AFC currently reports it.
        """
        self._screen._ws.send_method("printer.afc.status", {}, self._lane_status_cb)

    def _lane_status_cb(self, response, method, params):
        try:
            afc_data = response["result"]["status:"]["AFC"]
            lane_data = next(
                unit[self.lane] for name, unit in afc_data.items()
                if name != "system" and isinstance(unit, dict) and self.lane in unit
            )
            spool_id = int(lane_data.get("spool_id") or 0) or None
        except (KeyError, TypeError, ValueError, StopIteration):
            logging.error(f"Could not read spool for lane {self.lane}: {response}")
            return

        self.active_spool_id = spool_id
        # Redraw every row, so a previously highlighted spool is cleared too
        self.update_active_spool()
        if spool_id is not None:
            GLib.idle_add(self._scroll_to_active, spool_id)

    def set_active_spool(self, spool):
        self._set_lane_spool(spool.id)

    def clear_active_spool(self, sender=None):
        self.active_spool_id = None
        self._set_lane_spool(None)
        self.update_active_spool()

    def _set_lane_spool(self, spool_id):
        script = f"SET_SPOOL_ID LANE={self.lane}"
        if spool_id is not None:
            script += f" SPOOL_ID={spool_id}"
        if not self._screen._ws.send_method(
            "printer.gcode.script", {"script": script}, self._set_lane_spool_cb
        ):
            self._screen.show_popup_message(_("Error setting lane spool"))
            self.get_active_spool()

    def _set_lane_spool_cb(self, response, method, params):
        if "error" in response:
            logging.error(f"SET_SPOOL_ID failed: {response}")
            self._screen.show_popup_message(_("Error setting lane spool"))
        # AFC can refuse a spool (e.g. already on another lane) without an error reply
        self.get_active_spool()

    def process_update(self, action, data):
        # The global active spool says nothing about this lane
        if action != "notify_active_spool_set":
            super().process_update(action, data)

    def activate(self):
        self.get_active_spool()
