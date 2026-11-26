# Copyright (c) 2026, Klaimify and contributors
# For license information, please see license.txt
"""Checks that agrify_mill's Gate Entry / Loading Program run through this app.

Everything here reuses what Transport Management already owns:
* driver rules  -> ERPNext Driver status / licence expiry + `Vehicle Document` rows
* vehicle rules -> `services.availability.check_vehicle` (status, maintenance, trip overlap,
  capacity, expired documents) on the ERPNext Vehicle mirrored by `services.vehicle_bridge`
* audit        -> `Override Log`
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate, nowdate, time_diff_in_hours

from transport_management.services import availability, vehicle_bridge


# --------------------------------------------------------------------------- audit
def log_bypass(bypass_type, doc, details=None):
	"""Record in Override Log that a Procurement Settings bypass let `doc` through. Never blocks."""
	try:
		frappe.get_doc(
			{
				"doctype": "Override Log",
				"reference_doctype": doc.doctype,
				"reference_name": doc.name,
				"override_type": "Settings Bypass",
				"overridden_by": frappe.session.user,
				"overridden_on": frappe.utils.now_datetime(),
				"failed_checks": f"{bypass_type}: {details}" if details else bypass_type,
				"reason": _("Procurement Settings bypass for '{0}' is switched on").format(bypass_type),
			}
		).insert(ignore_permissions=True, ignore_links=True)  # a new document has no saved name yet
	except Exception:
		frappe.log_error(title="Override Log (settings bypass) failed", message=frappe.get_traceback())


# --------------------------------------------------------------------------- driver
def validate_driver(doc):
	"""Gate Entry / Loading Program: block a driver who is not Active, whose licence has expired,
	or who has an expired mandatory Vehicle Document. Procurement Settings > Bypass Driver
	Validity lets it through (and logs it once, on the document's first save)."""
	driver = doc.get("driver_name")
	if not driver:
		return
	values = frappe.db.get_value("Driver", driver, ["full_name", "status", "expiry_date"], as_dict=True)
	if not values:
		return

	today = getdate(nowdate())
	problems = []
	if values.status and values.status != "Active":
		problems.append(_("Driver status is {0}").format(values.status))
	if values.expiry_date and getdate(values.expiry_date) < today:
		problems.append(_("Driving licence expired on {0}").format(values.expiry_date))
	for d in availability.expired_documents("Driver", driver, today):
		problems.append(_("{0} expired on {1}").format(d.document_type, d.expiry_date))
	if not problems:
		return

	if cint(frappe.db.get_single_value("Procurement Settings", "bypass_driver_validity")):
		if doc.is_new():
			log_bypass("Driver Validity", doc, "; ".join(problems))
		return

	frappe.throw(
		_("Driver {0} cannot be used: {1}.").format(values.full_name or driver, "; ".join(problems)),
		title=_("Driver Not Allowed"),
	)


# --------------------------------------------------------------------------- loading program
def validate_loading_program(doc):
	validate_driver(doc)
	warn_vehicle_availability(doc)
	warn_vehicle_double_booking(doc)
	set_transit_time(doc)


def warn_vehicle_availability(doc):
	"""Warn (never block) using Transport Management's own availability rules: maintenance,
	trip overlap, capacity and expired documents of the mirrored ERPNext Vehicle."""
	if not (doc.vehicle_no and doc.date):
		return
	try:
		vehicle = vehicle_bridge.ensure_vehicle(doc.vehicle_no)
		if not vehicle:
			return
		start = get_datetime(f"{getdate(doc.date)} 00:00:00")
		end = get_datetime(f"{getdate(doc.date)} 23:59:59")
		load_kg = flt(doc.qty) * 100 or None  # Loading Program qty is in Quintal
		failures = availability.check_vehicle(vehicle, start, end, load_kg)
	except Exception:
		frappe.log_error(title="Loading Program availability check failed", message=frappe.get_traceback())
		return
	if failures:
		frappe.msgprint(
			availability.format_failures(failures),
			title=_("Vehicle {0}: availability warnings").format(doc.vehicle_no),
			indicator="orange",
		)


def warn_vehicle_double_booking(doc):
	"""Another live Loading Program for the same vehicle and date (Trip Plans can't see these)."""
	if not (doc.vehicle_no and doc.date):
		return
	others = frappe.get_all(
		"Loading Program",
		filters={
			"vehicle_no": doc.vehicle_no,
			"date": doc.date,
			"docstatus": ["<", 2],
			"status": ["!=", "Cancelled"],
			"name": ["!=", doc.name or ""],
		},
		pluck="name",
		limit=5,
	)
	if others:
		frappe.msgprint(
			_("Vehicle {0} is already booked on {1} in: {2}").format(doc.vehicle_no, doc.date, ", ".join(others)),
			title=_("Vehicle Already Booked"),
			indicator="orange",
		)


def set_transit_time(doc):
	if doc.get("trip_start_time") and doc.get("trip_end_time"):
		start, end = get_datetime(doc.trip_start_time), get_datetime(doc.trip_end_time)
		if end < start:
			frappe.throw(_("Trip End cannot be before Trip Start."))
		doc.actual_hours = flt(time_diff_in_hours(end, start), 2)
	else:
		doc.actual_hours = 0
