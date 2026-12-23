import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from infinics_uk.vat import treatments as t

MODULE = "Infinics UK"


def options(*values) -> str:
	return "\n".join(["", *values])


def treatment(insert_after, choices, **kwargs):
	return {
		"fieldname": "uk_vat_treatment",
		"label": "UK VAT Treatment",
		"fieldtype": "Select",
		"options": options(*choices),
		"insert_after": insert_after,
		"print_hide": 1,
		"module": MODULE,
		**kwargs,
	}


def get_custom_fields() -> dict:
	sales, purchases = list(t.SALES_BOXES), list(t.PURCHASE_BOXES)
	template_help = "Decides which boxes of the VAT return an invoice goes in"
	read_only = {"read_only": 1, "no_copy": 1}

	return {
		"Sales Taxes and Charges Template": [treatment("title", sales, description=template_help)],
		"Purchase Taxes and Charges Template": [treatment("title", purchases, description=template_help)],
		"Item Tax Template": [treatment("title", t.LINE_TREATMENTS, description=template_help)],
		"Sales Invoice": [treatment("taxes_and_charges", sales, **read_only)],
		"Purchase Invoice": [treatment("taxes_and_charges", purchases, **read_only)],
		"Sales Invoice Item": [treatment("item_tax_template", sales, **read_only)],
		"Purchase Invoice Item": [treatment("item_tax_template", purchases, **read_only)],
		"Journal Entry": [
			{
				"fieldname": "uk_vat_section",
				"label": "UK VAT Return",
				"fieldtype": "Section Break",
				"insert_after": "accounts",
				"collapsible": 1,
				"module": MODULE,
			},
			{
				"fieldname": "uk_vat_box",
				"label": "VAT in This Journal Goes In",
				"fieldtype": "Select",
				"options": options("Box 1: VAT due", "Box 4: VAT reclaimed"),
				"description": "Leave blank to put credits to the VAT account in box 1 and debits in box 4",
				"insert_after": "uk_vat_section",
				"no_copy": 1,
				"module": MODULE,
			},
			{
				"fieldname": "uk_vat_column",
				"fieldtype": "Column Break",
				"insert_after": "uk_vat_box",
				"module": MODULE,
			},
			{
				"fieldname": "uk_vat_net_sales",
				"label": "Net Sales for Box 6",
				"fieldtype": "Currency",
				"options": "Company:company:default_currency",
				"insert_after": "uk_vat_column",
				"no_copy": 1,
				"module": MODULE,
			},
			{
				"fieldname": "uk_vat_net_purchases",
				"label": "Net Purchases for Box 7",
				"fieldtype": "Currency",
				"options": "Company:company:default_currency",
				"insert_after": "uk_vat_net_sales",
				"no_copy": 1,
				"module": MODULE,
			},
		],
	}


def make_custom_fields():
	create_custom_fields(get_custom_fields(), ignore_validate=True)


def delete_custom_fields():
	for doctype, fields in get_custom_fields().items():
		for field in fields:
			name = frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True)
