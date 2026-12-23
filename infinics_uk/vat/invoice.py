"""Works out the VAT treatment of invoices, and stops combinations that would misstate a return."""

import frappe
from frappe import _
from frappe.utils import flt, parse_json

from infinics_uk.vat.accounts import get_accounts_by_role, get_return_accounts, is_uk_vat_company
from infinics_uk.vat.treatments import (
	EXEMPT,
	OUTSIDE_SCOPE,
	SELF_CHARGED,
	VAT,
	VAT_ON_PURCHASES,
	VAT_ON_SALES,
	WHOLE_INVOICE,
	ZERO,
	charges_no_vat,
	is_purchase,
	treatment_from_rate,
)


def before_validate(doc, method=None):
	"""Keep an item's own VAT rate off invoices whose treatment decides the VAT for every line.

	ERPNext puts the item's usual tax template back unless the tax category differs from the item's,
	so the category has to be set as well.
	"""
	treatment, tax_category = get_template_details(doc)
	if treatment not in WHOLE_INVOICE or not is_uk_vat_company(doc.company):
		return

	if tax_category:
		doc.tax_category = tax_category

	if not charges_no_vat(doc.doctype, treatment):
		return

	for item in doc.items:
		item.item_tax_template = None

	added = [row for row in doc.get("taxes") or [] if row.get("set_by_item_tax_template")]
	if added:
		doc.set("taxes", [row for row in doc.taxes if row not in added])


def validate(doc, method=None):
	if not is_uk_vat_company(doc.company):
		doc.uk_vat_treatment = None
		return

	set_treatments(doc)


def before_submit(doc, method=None):
	if is_uk_vat_company(doc.company) and doc.get("is_opening") != "Yes":
		validate_vat_amounts(doc)


def get_template_details(doc) -> tuple[str | None, str | None]:
	if not doc.get("taxes_and_charges"):
		return None, None

	doctype = "Purchase" if is_purchase(doc.doctype) else "Sales"
	return frappe.get_cached_value(
		f"{doctype} Taxes and Charges Template",
		doc.taxes_and_charges,
		["uk_vat_treatment", "tax_category"],
	) or (None, None)


def set_treatments(doc):
	header = get_template_details(doc)[0]
	doc.uk_vat_treatment = header
	for item in doc.items:
		item.uk_vat_treatment = get_line_treatment(doc, item, header)


def get_line_treatment(doc, item, header: str | None) -> str | None:
	if header in WHOLE_INVOICE:
		return header

	if item.get("item_tax_template"):
		treatment = frappe.get_cached_value("Item Tax Template", item.item_tax_template, "uk_vat_treatment")
		if treatment:
			return treatment

	rate = get_line_vat_rate(doc, item)
	if rate:
		return treatment_from_rate(rate)

	return header if header in (ZERO, EXEMPT, OUTSIDE_SCOPE) else None


def get_line_vat_rate(doc, item) -> float:
	roles = get_accounts_by_role(doc.company)
	side = VAT_ON_PURCHASES if is_purchase(doc.doctype) else VAT_ON_SALES
	accounts = {*roles.get(VAT, []), *roles.get(side, [])}
	rates = parse_json(item.get("item_tax_rate") or "{}")

	for row in doc.get("taxes") or []:
		if row.account_head not in accounts:
			continue

		if row.charge_type == "Actual":
			# VAT typed in as an amount, as happens with scanned or imported bills
			net = flt(doc.net_total)
			rate = flt(flt(row.tax_amount) / net * 100, 1) if net else 0
			return 20.0 if abs(rate - 20) <= 0.5 else rate

		rate = rates.get(row.account_head, row.rate)
		if rate != "N/A":
			return flt(rate)

	return 0.0


def validate_vat_amounts(doc):
	return_accounts = get_return_accounts(doc.company)
	totals: dict[str, float] = {}
	for row in doc.get("taxes") or []:
		role = return_accounts.get(row.account_head)
		if role:
			sign = -1 if row.get("add_deduct_tax") == "Deduct" else 1
			totals[role] = totals.get(role, 0) + sign * flt(row.base_tax_amount_after_discount_amount)

	treatment = doc.uk_vat_treatment
	self_charged_role = SELF_CHARGED.get(treatment) if is_purchase(doc.doctype) else None

	for role in set(SELF_CHARGED.values()) - {self_charged_role}:
		if flt(totals.get(role), 2):
			frappe.throw(
				_(
					"The tax row for {0} does not belong on this invoice. Choose the tax template again."
				).format(frappe.bold(_(role))),
				title=_("Check the VAT"),
			)

	if self_charged_role:
		if flt(sum(totals.values()), 2) or (totals and self_charged_role not in totals) or not totals:
			frappe.throw(
				_(
					"{0} needs VAT added and the same amount taken off again, so the supplier is paid the net amount. Choose the tax template again to put the rows back."
				).format(frappe.bold(_(treatment))),
				title=_("Check the VAT"),
			)
	elif charges_no_vat(doc.doctype, treatment) and any(flt(total, 2) for total in totals.values()):
		frappe.throw(
			_("{0} must not have VAT on it. Remove the VAT, or choose a different tax template.").format(
				frappe.bold(_(treatment))
			),
			title=_("Check the VAT"),
		)
