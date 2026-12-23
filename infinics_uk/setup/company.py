"""Creates the VAT accounts, tax templates and tax rules for one UK company."""

import frappe
from frappe import _

from infinics_uk.vat import treatments as t

COUNTRY = "United Kingdom"
CORE_TEMPLATE = "United Kingdom Tax"

LIABILITY_ACCOUNTS = {
	t.VAT: "VAT",
	t.REVERSE_CHARGE_DUE: "VAT Due on Reverse Charge Purchases",
	t.POSTPONED_IMPORT_DUE: "Import VAT Due (Postponed)",
	t.NI_ACQUISITION_DUE: "VAT Due on EU Goods into Northern Ireland",
	t.HMRC_PAYABLE: "VAT Payable to HMRC",
}
IRRECOVERABLE_ACCOUNT = "Irrecoverable VAT"

REVERSE_CHARGE_WORDING = "Reverse charge: customer to pay the VAT to HMRC. VAT rate 20%"

# title: (treatment, rate, row description)
SALES_TEMPLATES = {
	"UK VAT 20%": (t.STANDARD, 20, "VAT 20%"),
	"UK VAT 5%": (t.REDUCED, 5, "VAT 5%"),
	"UK VAT 0%": (t.ZERO, 0, "VAT 0%"),
	"UK VAT Exempt": (t.EXEMPT, 0, "Exempt from VAT"),
	"UK Outside the Scope of VAT": (t.OUTSIDE_SCOPE, 0, "Outside the scope of VAT"),
	"UK Domestic Reverse Charge": (t.DOMESTIC_REVERSE_CHARGE, 0, REVERSE_CHARGE_WORDING),
	"UK Export of Goods": (t.EXPORT_GOODS, 0, "VAT 0%, export of goods"),
	"UK Services to Overseas Customer": (t.SERVICES_TO_OVERSEAS, 0, "Outside the scope of UK VAT"),
	"UK Goods from NI to the EU": (t.NI_GOODS_TO_EU, 0, "VAT 0%, goods from Northern Ireland to the EU"),
}
PURCHASE_TEMPLATES = {
	"UK VAT 20%": (t.STANDARD, 20, "VAT 20%"),
	"UK VAT 5%": (t.REDUCED, 5, "VAT 5%"),
	"UK VAT 0%": (t.ZERO, 0, "VAT 0%"),
	"UK VAT Exempt": (t.EXEMPT, 0, "Exempt from VAT"),
	"UK Outside the Scope of VAT": (t.OUTSIDE_SCOPE, 0, "Outside the scope of VAT"),
	"UK VAT Not Reclaimable": (t.NOT_RECLAIMABLE, 20, "VAT 20%, not reclaimable"),
	"UK Domestic Reverse Charge": (t.DOMESTIC_REVERSE_CHARGE, 20, "VAT 20%, reverse charge"),
	"UK Services from Abroad": (t.SERVICES_FROM_ABROAD, 20, "VAT 20%, reverse charge"),
	"UK Import, Postponed VAT": (t.IMPORT_POSTPONED, 20, "Import VAT 20%, postponed"),
	"UK Import, VAT Paid at the Border": (t.IMPORT_VAT_AT_BORDER, 0, "No VAT on the supplier's invoice"),
	"UK Goods from the EU to NI": (t.NI_GOODS_FROM_EU, 20, "VAT 20%, goods from the EU"),
}
ITEM_TEMPLATES = {
	"UK VAT 20%": (t.STANDARD, 20),
	"UK VAT 5%": (t.REDUCED, 5),
	"UK VAT 0%": (t.ZERO, 0),
	"UK VAT Exempt": (t.EXEMPT, 0),
	"UK Outside the Scope of VAT": (t.OUTSIDE_SCOPE, 0),
}


def setup_new_company(company):
	"""Set up VAT for a UK company as it is created. Existing companies are never changed here."""
	if (
		company.country != COUNTRY
		or company.default_currency != "GBP"
		or not frappe.db.exists("Account", {"company": company.name})
	):
		return

	remove_core_templates(company.name)
	frappe.new_doc("UK VAT Settings", company=company.name).insert(ignore_permissions=True)


def remove_core_templates(company: str):
	"""ERPNext has just made one 20% template of its own, which would sit beside ours."""
	for doctype in (
		"Sales Taxes and Charges Template",
		"Purchase Taxes and Charges Template",
		"Item Tax Template",
	):
		name = frappe.db.get_value(doctype, {"title": CORE_TEMPLATE, "company": company})
		if name:
			frappe.delete_doc(doctype, name, ignore_permissions=True)


def get_or_create_accounts(company: str, existing: dict[str, str]) -> dict[str, str]:
	"""Return an account for every role the company does not have yet."""
	wanted = dict(LIABILITY_ACCOUNTS)
	if existing.keys() & {t.VAT_ON_SALES, t.VAT_ON_PURCHASES}:
		wanted.pop(t.VAT)

	accounts = {
		role: get_or_create_account(company, account_name, "Liability")
		for role, account_name in wanted.items()
		if role not in existing
	}
	if t.IRRECOVERABLE not in existing:
		accounts[t.IRRECOVERABLE] = get_or_create_account(company, IRRECOVERABLE_ACCOUNT, "Expense")
	return accounts


def get_or_create_account(company: str, account_name: str, root_type: str) -> str:
	name = frappe.db.get_value(
		"Account",
		{"company": company, "account_name": account_name, "root_type": root_type, "is_group": 0},
	)
	if name:
		return name

	account = frappe.new_doc(
		"Account",
		company=company,
		account_name=account_name,
		parent_account=get_parent_account(company, root_type),
		root_type=root_type,
		account_type="" if account_name == LIABILITY_ACCOUNTS[t.HMRC_PAYABLE] else "Tax",
	)
	account.insert(ignore_permissions=True)
	return account.name


def get_parent_account(company: str, root_type: str) -> str:
	filters = {"company": company, "root_type": root_type, "is_group": 1}
	preferred = (
		[{"account_type": "Tax"}, {"account_name": "Duties and Taxes"}]
		if root_type == "Liability"
		else [{"account_name": ("in", ["Administrative Expenses", "Indirect Expenses"])}]
	)
	for extra in [*preferred, {"parent_account": ("is", "set")}, {}]:
		parent = frappe.db.get_value("Account", {**filters, **extra}, order_by="lft")
		if parent:
			return parent

	frappe.throw(_("{0} has no {1} group in its chart of accounts").format(company, _(root_type)))


def make_templates(company: str, accounts: dict[str, str]):
	for title, details in SALES_TEMPLATES.items():
		make_invoice_template("Sales", company, title, details, accounts)

	for title, details in PURCHASE_TEMPLATES.items():
		make_invoice_template("Purchase", company, title, details, accounts)

	# An item template holding separate sales and purchase accounts makes ERPNext charge VAT twice.
	if t.VAT in accounts:
		for title, (treatment, rate) in ITEM_TEMPLATES.items():
			make_item_template(company, title, treatment, rate, accounts[t.VAT])


def make_invoice_template(side: str, company: str, title: str, details: tuple, accounts: dict[str, str]):
	doctype = f"{side} Taxes and Charges Template"
	if frappe.db.exists(doctype, {"title": title, "company": company}):
		return

	treatment, rate, description = details
	template = frappe.new_doc(doctype, title=title, company=company, uk_vat_treatment=treatment)
	if treatment in t.WHOLE_INVOICE:
		template.tax_category = get_or_create_tax_category(title)

	if treatment == t.STANDARD:
		template.is_default = not frappe.db.exists(doctype, {"company": company, "is_default": 1})

	cost_center = frappe.get_cached_value("Company", company, "cost_center")
	common = {"cost_center": cost_center, "included_in_print_rate": 0}
	if side == "Purchase":
		common.update({"category": "Total", "add_deduct_tax": "Add"})

	vat_account = accounts.get(t.VAT) or accounts.get(
		t.VAT_ON_SALES if side == "Sales" else t.VAT_ON_PURCHASES
	)
	template.append(
		"taxes",
		{
			**common,
			"charge_type": "On Net Total",
			"account_head": accounts[t.IRRECOVERABLE] if treatment == t.NOT_RECLAIMABLE else vat_account,
			"description": description,
			"rate": rate,
		},
	)
	if side == "Purchase" and treatment in t.SELF_CHARGED:
		# 100% of the row above, so a line at another rate still cancels out exactly
		template.append(
			"taxes",
			{
				**common,
				"add_deduct_tax": "Deduct",
				"charge_type": "On Previous Row Amount",
				"row_id": "1",
				"account_head": accounts[t.SELF_CHARGED[treatment]],
				"description": "VAT we account for ourselves",
				"rate": 100,
			},
		)
	template.insert(ignore_permissions=True)

	if template.tax_category:
		make_tax_rule(side, company, template)


def make_item_template(company: str, title: str, treatment: str, rate: float, account: str):
	if frappe.db.exists("Item Tax Template", {"title": title, "company": company}):
		return

	template = frappe.new_doc("Item Tax Template", title=title, company=company, uk_vat_treatment=treatment)
	template.append("taxes", {"tax_type": account, "tax_rate": rate})
	template.insert(ignore_permissions=True)


def get_or_create_tax_category(title: str) -> str:
	if not frappe.db.exists("Tax Category", title):
		frappe.new_doc("Tax Category", title=title).insert(ignore_permissions=True)
	return title


def make_tax_rule(side: str, company: str, template):
	"""Choosing the tax category on a customer or supplier then picks the right template."""
	field = f"{side.lower()}_tax_template"
	rule = {"tax_type": side, "company": company, "tax_category": template.tax_category}
	if not frappe.db.exists("Tax Rule", rule):
		frappe.new_doc("Tax Rule", **rule, **{field: template.name}).insert(ignore_permissions=True)
