import frappe


def check_app_permission() -> bool:
	"""Show the app tile to people who can open the VAT return."""
	if frappe.session.user == "Administrator":
		return True
	return bool({"Accounts User", "Accounts Manager", "Auditor"} & set(frappe.get_roles()))
