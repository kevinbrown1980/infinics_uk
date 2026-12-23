import frappe
from frappe import _

from infinics_uk.vat.vat_return import get_vat_return


def execute(filters: dict | None = None):
	filters = frappe._dict(filters or {})
	vat_return = get_vat_return(filters.company, filters.from_date, filters.to_date)
	entries = [entry for entry in vat_return.entries if not filters.box or entry.box == str(filters.box)]

	data = []
	for box in sorted({entry.box for entry in entries}):
		rows = [entry for entry in entries if entry.box == box]
		data += [{**row, "currency": "GBP"} for row in rows]
		data.append(
			{
				"party": _("Total for box {0}").format(box),
				"amount": sum(row.amount for row in rows),
				"currency": "GBP",
				"bold": 1,
			}
		)
	return get_columns(), data


def get_columns() -> list[dict]:
	return [
		{"fieldname": "box", "label": _("Box"), "fieldtype": "Data", "width": 60},
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 110},
		{"fieldname": "voucher_type", "label": _("Type"), "fieldtype": "Data", "width": 140},
		{
			"fieldname": "voucher_no",
			"label": _("Document"),
			"fieldtype": "Dynamic Link",
			"options": "voucher_type",
			"width": 190,
		},
		{"fieldname": "party", "label": _("Customer or Supplier"), "fieldtype": "Data", "width": 220},
		{"fieldname": "treatment", "label": _("VAT Treatment"), "fieldtype": "Data", "width": 260},
		{
			"fieldname": "amount",
			"label": _("Amount"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 140,
		},
		{
			"fieldname": "account",
			"label": _("VAT Account"),
			"fieldtype": "Link",
			"options": "Account",
			"width": 200,
		},
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
