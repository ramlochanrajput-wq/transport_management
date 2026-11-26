# Copyright (c) 2026, Klaimify and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"fieldname": "transporter", "label": _("Transporter"), "fieldtype": "Link", "options": "Supplier", "width": 200},
		{"fieldname": "trips", "label": _("Trips"), "fieldtype": "Int", "width": 70},
		{"fieldname": "vehicles", "label": _("Vehicles"), "fieldtype": "Int", "width": 80},
		{"fieldname": "supplier_weight", "label": _("Supplier Weight (Kg)"), "fieldtype": "Float", "width": 130},
		{"fieldname": "received_weight", "label": _("Weighbridge Weight (Kg)"), "fieldtype": "Float", "width": 150},
		{"fieldname": "shortage", "label": _("Shortage (Kg)"), "fieldtype": "Float", "width": 110},
		{"fieldname": "shortage_pct", "label": _("Shortage %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "shortage_amount", "label": _("Shortage Amount"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "freight_amount", "label": _("Freight Amount"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "final_amount", "label": _("Final Payable"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "avg_freight_per_trip", "label": _("Avg Freight / Trip"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "billed", "label": _("Billed Trips"), "fieldtype": "Int", "width": 90},
		{"fieldname": "pending_bill", "label": _("To Bill"), "fieldtype": "Int", "width": 80},
		{"fieldname": "avg_transit_hours", "label": _("Avg Transit (Hrs)"), "fieldtype": "Float", "width": 120},
		{"fieldname": "late_trips", "label": _("Late Trips"), "fieldtype": "Int", "width": 90},
	]


def get_data(filters):
	conditions = ["lc.docstatus = 1", "ge.creation BETWEEN %(from_date)s AND CONCAT(%(to_date)s, ' 23:59:59')"]
	if filters.transporter:
		conditions.append("lc.transporter = %(transporter)s")
	if filters.type:
		conditions.append("lc.type = %(type)s")
	if filters.company:
		conditions.append("lc.company = %(company)s")

	rows = frappe.db.sql(
		f"""
		SELECT lc.transporter,
			COUNT(lc.name) AS trips,
			COUNT(DISTINCT lc.vehicle_no) AS vehicles,
			SUM(lc.supplier_net_weight) AS supplier_weight,
			SUM(lc.weighbridge_net_weight) AS received_weight,
			SUM(lc.net_shortage) AS shortage,
			SUM(lc.shortage_amount) AS shortage_amount,
			SUM(lc.freight_amount) AS freight_amount,
			SUM(lc.final_amount) AS final_amount,
			SUM(lc.status = 'Billed') AS billed,
			SUM(lc.status = 'To Bill') AS pending_bill,
			AVG(NULLIF(lp.actual_hours, 0)) AS avg_transit_hours,
			SUM(lp.actual_hours > 0 AND lp.expected_hours > 0 AND lp.actual_hours > lp.expected_hours) AS late_trips
		FROM `tabLanded Cost` lc
		JOIN `tabGate Entry` ge ON ge.name = lc.gate_entry
		LEFT JOIN `tabLoading Program` lp ON lp.name = ge.loading_program
		WHERE {" AND ".join(conditions)}
		GROUP BY lc.transporter
		ORDER BY freight_amount DESC
		""",
		filters,
		as_dict=True,
	)
	for r in rows:
		r.shortage_pct = flt(r.shortage / r.supplier_weight * 100, 3) if flt(r.supplier_weight) else 0
		r.avg_freight_per_trip = flt(r.freight_amount) / r.trips if r.trips else 0
		r.avg_transit_hours = flt(r.avg_transit_hours, 2)
	return rows
