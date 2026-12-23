import frappe

from infinics_uk.vat.treatments import RETURN_ROLES


def is_uk_vat_company(company: str | None) -> bool:
	return bool(company and frappe.db.exists("UK VAT Settings", company, cache=True))


def get_accounts_by_role(company: str) -> dict[str, list[str]]:
	"""Return the VAT accounts of a company, keyed by what they are used for."""
	if not is_uk_vat_company(company):
		return {}

	roles: dict[str, list[str]] = {}
	for row in frappe.get_cached_doc("UK VAT Settings", company).accounts:
		roles.setdefault(row.role, []).append(row.account)
	return roles


def get_return_accounts(company: str) -> dict[str, str]:
	"""Map each account that feeds boxes 1, 2 and 4 to its role."""
	return {
		account: role
		for role, accounts in get_accounts_by_role(company).items()
		if role in RETURN_ROLES
		for account in accounts
	}
