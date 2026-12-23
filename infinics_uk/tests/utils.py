import frappe
from frappe.utils import getdate

from infinics_uk.overrides.company import UK_CHART

UK_COMPANY = "Test UK Trading Ltd"


def before_tests():
	"""Finish the setup wizard the way a new UK customer would, with the UK chart."""
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	frappe.clear_cache()
	if not frappe.db.count("Company"):
		setup_complete(
			{
				"currency": "GBP",
				"full_name": "Test User",
				"company_name": UK_COMPANY,
				"company_abbr": "TUK",
				"timezone": "Europe/London",
				"country": "United Kingdom",
				"fy_start_date": "2026-01-01",
				"fy_end_date": "2026-12-31",
				"language": "english",
				"email": "test@example.com",
				"password": frappe.generate_hash(length=16),
				"chart_of_accounts": UK_CHART,
			}
		)
	frappe.db.commit()  # nosemgrep


def make_company(name: str, abbr: str, chart: str = UK_CHART, **kwargs):
	if frappe.db.exists("Company", name):
		return frappe.get_doc("Company", name)

	return frappe.get_doc(
		{
			"doctype": "Company",
			"company_name": name,
			"abbr": abbr,
			"country": "United Kingdom",
			"default_currency": "GBP",
			"chart_of_accounts": chart,
			"tax_id": "GB123456789",
			"enable_perpetual_inventory": 0,
			**kwargs,
		}
	).insert()


def make_fiscal_year(year: int):
	name = f"UK Test {year}"
	start, end = getdate(f"{year}-01-01"), getdate(f"{year}-12-31")
	if not frappe.db.exists("Fiscal Year", {"year_start_date": ("<=", start), "year_end_date": (">=", end)}):
		frappe.get_doc(
			{"doctype": "Fiscal Year", "year": name, "year_start_date": start, "year_end_date": end}
		).insert()


def make_party(doctype: str, name: str, **kwargs) -> str:
	if not frappe.db.exists(doctype, name):
		field = doctype.lower()
		frappe.get_doc(
			{"doctype": doctype, f"{field}_name": name, f"{field}_type": "Company", **kwargs}
		).insert()
	return name


def make_item(name: str, item_tax_template: str | None = None) -> str:
	if not frappe.db.exists("Item", name):
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": name,
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}),
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		)
		if item_tax_template:
			item.append("taxes", {"item_tax_template": item_tax_template})
		item.insert()
	return name


def make_invoice(company, party, lines, template=None, date="2026-08-15", submit=True, **kwargs):
	"""`lines` holds (rate, line VAT title or None, item code) in any length."""
	from erpnext.controllers.accounts_controller import get_taxes_and_charges

	doctype = kwargs.pop("doctype", "Sales Invoice")
	is_sales = doctype == "Sales Invoice"
	abbr = company.abbr
	invoice = frappe.new_doc(
		doctype,
		company=company.name,
		posting_date=date,
		set_posting_time=1,
		due_date=date,
		**{"customer" if is_sales else "supplier": party},
	)
	if not is_sales:
		invoice.bill_no = frappe.generate_hash(length=8)
		invoice.bill_date = date

	for line in lines:
		rate, line_vat, item = (*line, None, None)[:3] if isinstance(line, tuple) else (line, None, None)
		invoice.append(
			"items",
			{
				"item_code": item or make_item("UK Test Service"),
				"qty": -1 if kwargs.get("is_return") else 1,
				"rate": rate,
				"price_list_rate": rate,
				"cost_center": company.cost_center,
				"item_tax_template": f"{line_vat} - {abbr}" if line_vat else None,
				**(
					{"income_account": f"4010 - Sales - {abbr}"}
					if is_sales
					else {"expense_account": f"5010 - Purchases - {abbr}"}
				),
			},
		)

	if template:
		invoice.taxes_and_charges = f"{template} - {abbr}"
		side = "Sales" if is_sales else "Purchase"
		for row in get_taxes_and_charges(f"{side} Taxes and Charges Template", invoice.taxes_and_charges):
			invoice.append("taxes", row)

	taxes = kwargs.pop("taxes", None)
	invoice.update(kwargs)
	if taxes is not None:
		invoice.set("taxes", taxes)

	invoice.insert()
	if submit:
		invoice.submit()
	return invoice


def make_journal(company, rows, date="2026-08-20", **kwargs):
	journal = frappe.new_doc(
		"Journal Entry", company=company.name, posting_date=date, voucher_type="Journal Entry", **kwargs
	)
	for account, debit, credit in rows:
		journal.append(
			"accounts",
			{
				"account": f"{account} - {company.abbr}",
				"debit_in_account_currency": debit,
				"credit_in_account_currency": credit,
				"cost_center": company.cost_center,
			},
		)
	journal.insert()
	journal.submit()
	return journal
