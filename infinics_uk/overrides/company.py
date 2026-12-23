import json

import frappe
from erpnext.setup.doctype.company.company import Company

from infinics_uk.setup.company import setup_new_company

UK_CHART = "UK - Standard Chart of Accounts (Infinics)"
ERPNEXT_CHART = "Standard with Numbers"
# ERPNext fills in the rest by account type, which cannot tell these apart
DEFAULT_ACCOUNTS = {
	"default_receivable_account": "Debtors",
	"default_payable_account": "Creditors",
	"default_bank_account": "Current Account",
}


def get_uk_chart() -> dict:
	with open(frappe.get_app_path("infinics_uk", "data", "gb_chart_of_accounts.json")) as file:
		return json.load(file)["tree"]


class UKCompany(Company):
	def on_update(self):
		if frappe.db.exists("Account", {"company": self.name}):
			return super().on_update()

		if self.chart_of_accounts == UK_CHART:
			self.set_up_with_uk_chart()
		else:
			super().on_update()

		setup_new_company(self)

	def set_up_with_uk_chart(self):
		"""ERPNext only finds charts inside its own folder and fails on any other name.

		While it sets the company up it sees one of its own charts. The company is read again from
		the database part way through, so the name has to be changed there too.
		"""
		self.flags.use_uk_chart = True
		self.set_chart_name(ERPNEXT_CHART)
		super().on_update()
		self.set_chart_name(UK_CHART)
		self.flags.use_uk_chart = False

	def set_chart_name(self, chart: str):
		self.chart_of_accounts = chart
		frappe.db.set_value("Company", self.name, "chart_of_accounts", chart, update_modified=False)

	def create_default_accounts(self):
		if not self.flags.use_uk_chart:
			return super().create_default_accounts()

		from erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts import create_charts

		frappe.local.flags.ignore_root_company_validation = True
		create_charts(self.name, custom_chart=get_uk_chart())

		for field, account_name in DEFAULT_ACCOUNTS.items():
			self.db_set(
				field, frappe.db.get_value("Account", {"company": self.name, "account_name": account_name})
			)
