import json

import frappe
from frappe.tests import IntegrationTestCase

from infinics_uk.overrides.chart_of_accounts import get_charts_for_country, get_coa
from infinics_uk.overrides.company import UK_CHART, get_uk_chart
from infinics_uk.setup.company import (
	ITEM_TEMPLATES,
	PURCHASE_TEMPLATES,
	SALES_TEMPLATES,
	make_templates,
)
from infinics_uk.tests.utils import UK_COMPANY, make_company
from infinics_uk.vat import treatments as t
from infinics_uk.vat.accounts import get_accounts_by_role


class TestChartOfAccounts(IntegrationTestCase):
	def test_numbers_and_names_are_unique_and_categories_exist(self):
		numbers, names, categories = [], [], set()

		def walk(tree):
			for name, account in tree.items():
				if isinstance(account, dict):
					names.append(name)
					numbers.append(account["account_number"])
					if account.get("account_category"):
						categories.add(account["account_category"])
					walk(account)

		walk(get_uk_chart())
		self.assertEqual(len(numbers), len(set(numbers)))
		self.assertEqual(len(names), len(set(names)))
		self.assertFalse(categories - set(frappe.get_all("Account Category", pluck="name")))

	def test_chart_is_offered_for_the_uk_only(self):
		self.assertEqual(get_charts_for_country("United Kingdom", True)[0], UK_CHART)
		self.assertNotIn(UK_CHART, get_charts_for_country("France", True))

	def test_setup_wizard_preview(self):
		roots = get_coa("Account", "All Accounts", chart=UK_CHART)
		self.assertEqual(
			{root["value"].split(" - ")[-1] for root in roots},
			{"Assets", "Liabilities", "Capital and Reserves", "Income", "Expenses"},
		)


class TestCompanySetup(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = make_company(UK_COMPANY, "TUK")

	def test_new_company_gets_the_uk_chart(self):
		company = frappe.get_doc("Company", self.company.name)
		self.assertEqual(company.chart_of_accounts, UK_CHART)
		self.assertEqual(company.default_receivable_account, "1110 - Debtors - TUK")
		self.assertEqual(company.default_payable_account, "2110 - Creditors - TUK")
		self.assertEqual(company.default_income_account, "4010 - Sales - TUK")
		self.assertEqual(company.default_expense_account, "5010 - Purchases - TUK")
		self.assertEqual(company.default_bank_account, "1210 - Current Account - TUK")
		self.assertEqual(company.round_off_account, "6740 - Round Off - TUK")
		self.assertEqual(company.write_off_account, "6730 - Write Off - TUK")
		self.assertEqual(company.exchange_gain_loss_account, "7040 - Exchange Gain/Loss - TUK")
		self.assertEqual(company.disposal_account, "6830 - Gain/Loss on Asset Disposal - TUK")

	def test_vat_accounts_come_from_the_chart(self):
		self.assertEqual(
			get_accounts_by_role(self.company.name),
			{
				t.VAT: ["2201 - VAT - TUK"],
				t.REVERSE_CHARGE_DUE: ["2202 - VAT Due on Reverse Charge Purchases - TUK"],
				t.POSTPONED_IMPORT_DUE: ["2203 - Import VAT Due (Postponed) - TUK"],
				t.NI_ACQUISITION_DUE: ["2204 - VAT Due on EU Goods into Northern Ireland - TUK"],
				t.HMRC_PAYABLE: ["2210 - VAT Payable to HMRC - TUK"],
				t.IRRECOVERABLE: ["6720 - Irrecoverable VAT - TUK"],
			},
		)
		self.assertEqual(frappe.db.count("Account", {"company": self.company.name, "account_name": "VAT"}), 1)

	def test_templates(self):
		for doctype, expected in (
			("Sales Taxes and Charges Template", SALES_TEMPLATES),
			("Purchase Taxes and Charges Template", PURCHASE_TEMPLATES),
			("Item Tax Template", ITEM_TEMPLATES),
		):
			titles = frappe.get_all(doctype, {"company": self.company.name}, pluck="title")
			self.assertEqual(sorted(titles), sorted(expected))

		for side in ("Sales", "Purchase"):
			self.assertEqual(
				frappe.db.get_value(
					f"{side} Taxes and Charges Template",
					{"company": self.company.name, "is_default": 1},
					"title",
				),
				"UK VAT 20%",
			)

	def test_setup_can_run_twice(self):
		before = frappe.db.count("Tax Rule", {"company": self.company.name})
		accounts = {role: rows[0] for role, rows in get_accounts_by_role(self.company.name).items()}
		make_templates(self.company.name, accounts)
		self.assertEqual(frappe.db.count("Tax Rule", {"company": self.company.name}), before)

	def test_every_treatment_has_boxes(self):
		for details in SALES_TEMPLATES.values():
			self.assertIn(details[0], t.SALES_BOXES)
		for details in PURCHASE_TEMPLATES.values():
			self.assertIn(details[0], t.PURCHASE_BOXES)

	def test_company_outside_the_uk_is_left_alone(self):
		company = make_company(
			"Test French Company", "TFR", "Standard", country="France", default_currency="EUR"
		)
		self.assertFalse(frappe.db.exists("UK VAT Settings", company.name))

	def test_existing_company_on_another_chart(self):
		company = make_company("Test Older UK Company", "TOU", "Standard")
		# as it would be if the company had been there before the app
		frappe.delete_doc("UK VAT Settings", company.name)
		company.reload()
		company.save()
		self.assertFalse(frappe.db.exists("UK VAT Settings", company.name))

		frappe.new_doc("UK VAT Settings", company=company.name).insert()
		roles = get_accounts_by_role(company.name)
		self.assertEqual(roles[t.VAT], ["VAT - TOU"])
		self.assertEqual(roles[t.HMRC_PAYABLE], ["VAT Payable to HMRC - TOU"])

	def test_settings_refuse_accounts_of_another_company(self):
		other = make_company("Test Second UK Company", "TSU")
		settings = frappe.get_doc("UK VAT Settings", other.name)
		settings.accounts[0].account = "2201 - VAT - TUK"
		self.assertRaises(frappe.ValidationError, settings.save)

	def test_company_that_already_splits_sales_and_purchase_vat(self):
		company = make_company("Test Split VAT Company", "TSV", "Standard")
		for doctype in ("Tax Rule", "Item Tax Template"):
			for name in frappe.get_all(doctype, {"company": company.name}, pluck="name"):
				frappe.delete_doc(doctype, name)
		frappe.delete_doc("UK VAT Settings", company.name)

		accounts = {}
		for name in ("Output VAT", "Input VAT"):
			accounts[name] = (
				frappe.get_doc(
					{
						"doctype": "Account",
						"account_name": name,
						"company": company.name,
						"parent_account": "Duties and Taxes - TSV",
						"account_type": "Tax",
					}
				)
				.insert()
				.name
			)
		frappe.get_doc(
			{
				"doctype": "UK VAT Settings",
				"company": company.name,
				"accounts": [
					{"role": t.VAT_ON_SALES, "account": accounts["Output VAT"]},
					{"role": t.VAT_ON_PURCHASES, "account": accounts["Input VAT"]},
				],
			}
		).insert()
		self.assertNotIn(t.VAT, get_accounts_by_role(company.name))
		# with both accounts in one item template, ERPNext would charge VAT twice
		self.assertFalse(frappe.db.exists("Item Tax Template", {"company": company.name}))
