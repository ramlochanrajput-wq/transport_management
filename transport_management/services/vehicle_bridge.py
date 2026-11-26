# Copyright (c) 2026, Klaimify and contributors
# For license information, please see license.txt
"""Mirror agrify_mill's `Vehicle No` master onto the ERPNext `Vehicle` this app works with.

Once mirrored, the vehicle takes part in everything Transport Management already does:
document-expiry reminders, availability checks, fleet map / live location, fuel and
maintenance logs, trip plans.
"""

import frappe
from frappe.utils import flt

# Vehicle No date field -> Vehicle Document Type
DOCUMENT_MAP = (
	("insurance_validity", "Insurance"),
	("rc_validity", "Registration Certificate"),
	("puc_validity", "Pollution (PUC)"),
	("fitness_validity", "Fitness Certificate"),
	("permit", "National Permit"),
)
FALLBACK = {"make": "Unknown", "model": "Unknown"}


def ensure_vehicle(vehicle_no):
	"""Return the ERPNext Vehicle for a Vehicle No, creating / refreshing it on demand."""
	if not vehicle_no or not frappe.db.exists("Vehicle No", vehicle_no):
		return None
	return _sync(frappe.get_doc("Vehicle No", vehicle_no))


def sync_vehicle(doc, method=None):
	"""doc_event (Vehicle No on_update). A sync problem must never block the master."""
	try:
		_sync(doc)
	except Exception:
		frappe.log_error(title="Vehicle No -> Vehicle sync failed", message=frappe.get_traceback())


def sync_all_vehicles():
	"""One-off / maintenance: mirror every Vehicle No. `bench --site <s> execute
	transport_management.services.vehicle_bridge.sync_all_vehicles`."""
	count = 0
	for name in frappe.get_all("Vehicle No", pluck="name"):
		if ensure_vehicle(name):
			count += 1
		if count % 200 == 0:
			frappe.db.commit()
	frappe.db.commit()
	return count


def _sync(vn):
	plate = vn.vehicle_no
	exists = frappe.db.exists("Vehicle", plate)
	vehicle = frappe.get_doc("Vehicle", plate) if exists else frappe.new_doc("Vehicle")

	values = {
		"license_plate": plate,
		"make": vn.make or vehicle.make or FALLBACK["make"],
		"model": vn.model or vehicle.model or FALLBACK["model"],
		"tm_vehicle_type": vn.get("vehicle_type") or vehicle.get("tm_vehicle_type"),
		"tm_vendor": vn.transporter or None,
		"tm_ownership": "Vendor Owned" if vn.transporter else (vehicle.get("tm_ownership") or "Company Owned"),
	}
	if flt(vn.net_carrying_capacity):  # Vehicle No holds tonnes; Vehicle holds kg
		values["tm_capacity_kg"] = flt(vn.net_carrying_capacity) * 1000
	if not exists:
		values.update({"last_odometer": 0, "fuel_type": "Diesel", "uom": "Meter"})

	changed = not exists
	for key, value in values.items():
		if vehicle.get(key) != value and not (vehicle.get(key) is None and value is None):
			vehicle.set(key, value)
			changed = True

	mandatory = {
		d.name: d.is_mandatory
		for d in frappe.get_all("Vehicle Document Type", fields=["name", "is_mandatory"], filters={"applies_to": ["in", ["Vehicle", "Both"]]})
	}
	rows = {r.document_type: r for r in vehicle.get("tm_documents") or []}
	for fieldname, doc_type in DOCUMENT_MAP:
		expiry = vn.get(fieldname)
		if not expiry or doc_type not in mandatory:
			continue
		row = rows.get(doc_type)
		if row is None:
			vehicle.append("tm_documents", {"document_type": doc_type, "expiry_date": expiry, "is_mandatory": mandatory[doc_type]})
			changed = True
		elif row.expiry_date != expiry:
			row.expiry_date = expiry
			changed = True

	if changed:
		vehicle.flags.ignore_permissions = True
		vehicle.save() if exists else vehicle.insert()
	return plate
