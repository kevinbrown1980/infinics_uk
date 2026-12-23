import frappe
from frappe import _
from frappe.model.document import Document

from infinics_uk.setup.company import COUNTRY, get_or_create_accounts, make_templates
from infinics_uk.vat.treatments import VAT, VAT_ON_PURCHASES, VAT_ON_SALES


class UKVATSettings(Document):
	def before_validate(self):
		self.validate_company()
		existing = {row.role: row.account for row in self.accounts if row.role}
		if self.is_new():
			for role, account in get_or_create_accounts(self.company, existing).items():
				self.append("accounts", {"role": role, "account": account})

	def validate(self):
		self.validate_accounts()
		self.validate_roles()

	def on_update(self):
		"""Templates that already exist are left as they are."""
		make_templates(self.company, {row.role: row.account for row in reversed(self.accounts)})

	def validate_company(self):
		country, currency = frappe.get_cached_value(
			"Company", self.company, ["country", "default_currency"]
		) or (None, None)
		if country != COUNTRY or currency != "GBP":
			frappe.throw(
				_("{0} must be a United Kingdom company that keeps its accounts in pounds").format(
					frappe.bold(self.company)
				)
			)

	def validate_accounts(self):
		used = set()
		for row in self.accounts:
			company, is_group = frappe.get_cached_value("Account", row.account, ["company", "is_group"])
			if company != self.company or is_group:
				frappe.throw(
					_("Row {0}: {1} must be an account of {2} that can be posted to, not a group").format(
						row.idx, frappe.bold(row.account), self.company
					)
				)
			if row.account in used:
				frappe.throw(_("Row {0}: {1} is listed twice").format(row.idx, frappe.bold(row.account)))
			used.add(row.account)

	def validate_roles(self):
		roles = {row.role for row in self.accounts}
		if VAT not in roles and not {VAT_ON_SALES, VAT_ON_PURCHASES} <= roles:
			frappe.throw(
				_("Choose an account for {0}, or one each for {1} and {2}").format(
					frappe.bold(_(VAT)), frappe.bold(_(VAT_ON_SALES)), frappe.bold(_(VAT_ON_PURCHASES))
				)
			)
