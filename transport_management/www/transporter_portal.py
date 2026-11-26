# Copyright (c) 2026, Klaimify and contributors
# For license information, please see license.txt
"""Read-only portal for transporters: their trips, freight status, document expiry, last seen.

A website user sees data only for Suppliers that list them under Supplier > Portal Users.
"""

import frappe
from frappe import _
from frappe.utils import add_days, nowdate

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to view the Transporter Portal."), frappe.PermissionError)

	transporters = frappe.get_all(
		"Portal User", filters={"parenttype": "Supplier", "user": frappe.session.user}, pluck="parent", ignore_permissions=True
	)
	context.no_cache = 1
	context.title = _("Transporter Portal")
	context.transporters = transporters
	context.trips, context.documents = [], []
	if not transporters:
		return

	context.trips = frappe.get_all(
		"Landed Cost",
		filters={"transporter": ["in", transporters], "docstatus": 1},
		fields=["name", "creation", "type", "vehicle_no", "net_shortage", "freight_amount", "shortage_amount", "final_amount", "status"],
		order_by="creation desc",
		limit=100,
		ignore_permissions=True,
	)
	soon = add_days(nowdate(), 30)
	context.documents = frappe.db.sql(
		"""
		select d.parenttype as kind, d.parent as name, d.document_type, d.expiry_date, v.tm_last_seen as last_seen
		from `tabVehicle Document` d
		left join `tabVehicle` v on d.parenttype = 'Vehicle' and v.name = d.parent
		left join `tabDriver` dr on d.parenttype = 'Driver' and dr.name = d.parent
		where d.expiry_date <= %(soon)s
			and ((d.parenttype = 'Vehicle' and v.tm_vendor in %(t)s) or (d.parenttype = 'Driver' and dr.transporter in %(t)s))
		order by d.expiry_date
		""",
		{"soon": soon, "t": tuple(transporters)},
		as_dict=True,
	)
