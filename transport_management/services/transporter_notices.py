# Copyright (c) 2026, Klaimify and contributors
# For license information, please see license.txt
"""Tell the vendor (Supplier / transporter) about their own expiring documents.

`scheduler.jobs.send_document_reminders` notifies the mill's coordinators; the transporter who
actually has to renew the paper was never told. One digest mail per transporter per day, at
the reminder offsets configured in Transport Settings (and daily once expired).
"""

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate

from transport_management.utils import get_settings


def send_transporter_document_digest():
	days = get_settings().get_reminder_days()
	today = getdate(nowdate())
	lines = {}  # transporter -> [str]

	def collect(parenttype, owner_field, owner_label):
		rows = frappe.db.sql(
			f"""
			select d.parent, d.document_type, d.expiry_date, p.`{owner_field}` as owner_supplier
			from `tabVehicle Document` d join `tab{parenttype}` p on p.name = d.parent
			where d.parenttype = %s and d.expiry_date is not null and ifnull(p.`{owner_field}`, '') != ''
			""",
			parenttype,
			as_dict=True,
		)
		for r in rows:
			left = date_diff(r.expiry_date, today)
			if left < 0 or left in days:
				state = _("EXPIRED") if left < 0 else _("expires in {0} day(s)").format(left)
				lines.setdefault(r.owner_supplier, []).append(
					f"{owner_label} {r.parent} - {r.document_type} {state} ({r.expiry_date})"
				)

	collect("Vehicle", "tm_vendor", _("Vehicle"))
	collect("Driver", "transporter", _("Driver"))

	sent = 0
	for supplier, items in lines.items():
		email = frappe.db.get_value("Supplier", supplier, "email_id")
		if not email:
			continue
		body = "<p>{}</p><ul>{}</ul>".format(
			_("Please renew the following documents:"), "".join(f"<li>{frappe.utils.escape_html(i)}</li>" for i in items)
		)
		try:
			frappe.sendmail(recipients=[email], subject=_("Documents due for renewal"), message=body, now=False)
			sent += 1
		except Exception:
			frappe.log_error(title="Transporter document digest failed", message=frappe.get_traceback())
	return sent
