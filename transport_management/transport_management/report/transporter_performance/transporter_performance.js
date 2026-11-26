// Copyright (c) 2026, Klaimify and contributors
// For license information, please see license.txt

frappe.query_reports["Transporter Performance"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -1), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "transporter", label: __("Transporter"), fieldtype: "Link", options: "Supplier" },
		{ fieldname: "type", label: __("Trip Type"), fieldtype: "Select", options: "\nLoading\nUnloading" },
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company" },
	],
};
