import frappe
from frappe.tests import IntegrationTestCase

from infinics_uk.infinics_uk.report.uk_vat_return.uk_vat_return import execute
from infinics_uk.infinics_uk.report.uk_vat_return_detail.uk_vat_return_detail import execute as execute_detail
from infinics_uk.tests.utils import (
	make_company,
	make_fiscal_year,
	make_invoice,
	make_item,
	make_journal,
	make_party,
)
from infinics_uk.vat import treatments as t
from infinics_uk.vat.vat_return import get_vat_return

PERIOD = ("2026-07-01", "2026-09-30")
VAT = "2201 - VAT"


class TestVATReturn(IntegrationTestCase):
	def setUp(self):
		make_fiscal_year(2026)
		self.company = make_company("Test VAT Return Ltd", "TVR")
		self.customer = make_party("Customer", "UK Test Customer")
		self.supplier = make_party("Supplier", "UK Test Supplier")

	def tearDown(self):
		frappe.db.rollback()

	def sell(self, lines, template="UK VAT 20%", **kwargs):
		return make_invoice(self.company, self.customer, lines, template, **kwargs)

	def buy(self, lines, template="UK VAT 20%", **kwargs):
		return make_invoice(
			self.company, self.supplier, lines, template, doctype="Purchase Invoice", **kwargs
		)

	def vat_return(self):
		return get_vat_return(self.company.name, *PERIOD)

	def assert_boxes(self, **expected):
		"""Boxes left out are expected to be zero."""
		boxes = self.vat_return().get_exact_boxes()
		wanted = {str(number): 0 for number in range(1, 10)}
		wanted.update({key.removeprefix("box"): value for key, value in expected.items()})
		self.assertEqual(boxes, wanted)

	# Sales

	def test_standard_sale(self):
		self.sell([1000])
		self.assert_boxes(box1=200, box3=200, box5=200, box6=1000)

	def test_mixed_rates_on_one_sale(self):
		invoice = self.sell([500, (300, "UK VAT 5%"), (200, "UK VAT 0%"), (100, "UK VAT Exempt")])
		self.assertEqual(
			[item.uk_vat_treatment for item in invoice.items], [t.STANDARD, t.REDUCED, t.ZERO, t.EXEMPT]
		)
		# 500 x 20% + 300 x 5%
		self.assert_boxes(box1=115, box3=115, box5=115, box6=1100)

	def test_credit_note_comes_off(self):
		invoice = self.sell([1000])
		self.sell([100], is_return=1, return_against=invoice.name)
		self.assert_boxes(box1=180, box3=180, box5=180, box6=900)

	def test_price_including_vat(self):
		self.sell(
			[120],
			taxes=[
				{
					"charge_type": "On Net Total",
					"account_head": f"{VAT} - TVR",
					"description": "VAT",
					"rate": 20,
					"included_in_print_rate": 1,
				}
			],
		)
		self.assert_boxes(box1=20, box3=20, box5=20, box6=100)

	def test_carriage_is_part_of_net_sales(self):
		self.sell(
			[100],
			taxes=[
				{
					"charge_type": "Actual",
					"account_head": "4030 - Carriage Charged to Customers - TVR",
					"description": "Carriage",
					"tax_amount": 30,
				},
				{
					"charge_type": "On Previous Row Total",
					"row_id": 1,
					"account_head": f"{VAT} - TVR",
					"description": "VAT",
					"rate": 20,
				},
			],
		)
		self.assert_boxes(box1=26, box3=26, box5=26, box6=130)

	def test_reverse_charge_sale(self):
		invoice = self.sell([2000], "UK Domestic Reverse Charge")
		self.assertEqual(invoice.grand_total, 2000)
		self.assertIn("Reverse charge", invoice.taxes[0].description)
		self.assert_boxes(box6=2000)

	def test_export_of_an_item_that_normally_has_vat(self):
		item = make_item("UK Test Standard Rated Item", "UK VAT 20% - TVR")
		self.assertEqual(self.sell([(100, "UK VAT 20%", item)]).grand_total, 120)

		export = self.sell([(700, "UK VAT 20%", item)], "UK Export of Goods")
		self.assertEqual(export.grand_total, 700)
		self.assertEqual(export.items[0].uk_vat_treatment, t.EXPORT_GOODS)
		self.assert_boxes(box1=20, box3=20, box5=20, box6=800)

	def test_overseas_services_and_goods_from_northern_ireland(self):
		self.sell([400], "UK Services to Overseas Customer")
		self.sell([600], "UK Goods from NI to the EU")
		self.assert_boxes(box6=1000, box8=600)

	def test_outside_the_scope(self):
		self.sell([50], "UK Outside the Scope of VAT")
		self.buy([75], "UK Outside the Scope of VAT")
		self.assert_boxes()

	def test_foreign_currency_sale_is_reported_in_pounds(self):
		receivable = frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": "Debtors USD",
				"company": self.company.name,
				"parent_account": "1100 - Trade Debtors - TVR",
				"account_type": "Receivable",
				"account_currency": "USD",
			}
		).insert()
		customer = make_party("Customer", "UK Test US Customer", default_currency="USD")
		make_invoice(
			self.company,
			customer,
			[1000],
			"UK Export of Goods",
			currency="USD",
			conversion_rate=0.8,
			debit_to=receivable.name,
		)
		self.assert_boxes(box6=800)

	# Purchases

	def test_standard_purchase_and_debit_note(self):
		invoice = self.buy([800])
		self.buy([50], is_return=1, return_against=invoice.name)
		self.assert_boxes(box4=150, box5=-150, box7=750)

	def test_reverse_charge_purchase(self):
		invoice = self.buy([1500, (100, "UK VAT 5%")], "UK Domestic Reverse Charge")
		# the supplier is paid the net amount only
		self.assertEqual(invoice.grand_total, 1600)
		# 1,500 x 20% + 100 x 5%, due and reclaimed, and nothing in box 6
		self.assert_boxes(box1=305, box3=305, box4=305, box7=1600)

	def test_services_from_abroad(self):
		self.buy([250], "UK Services from Abroad")
		self.assert_boxes(box1=50, box3=50, box4=50, box6=250, box7=250)

	def test_imports(self):
		self.buy([900], "UK Import, Postponed VAT")
		self.buy([350], "UK Import, VAT Paid at the Border")
		self.assert_boxes(box1=180, box3=180, box4=180, box7=1250)

	def test_goods_from_the_eu_to_northern_ireland(self):
		self.buy([600], "UK Goods from the EU to NI")
		self.assert_boxes(box2=120, box3=120, box4=120, box7=600, box9=600)

	def test_vat_that_cannot_be_reclaimed(self):
		invoice = self.buy([100], "UK VAT Not Reclaimable")
		self.assertEqual(invoice.grand_total, 120)
		self.assert_boxes(box7=100)

	def test_exempt_purchase(self):
		self.buy([240], "UK VAT Exempt")
		self.assert_boxes(box7=240)

	def test_reverse_charge_is_picked_from_the_supplier(self):
		from erpnext.accounts.party import get_party_details

		supplier = make_party("Supplier", "UK Test Subcontractor", tax_category="UK Domestic Reverse Charge")
		details = get_party_details(
			party=supplier, party_type="Supplier", company=self.company.name, doctype="Purchase Invoice"
		)
		self.assertEqual(details.taxes_and_charges, "UK Domestic Reverse Charge - TVR")

	# Journals and payments

	def test_fuel_scale_charge(self):
		make_journal(self.company, [("6430 - Fuel", 30, 0), (VAT, 0, 30)], uk_vat_net_sales=150)
		self.assert_boxes(box1=30, box3=30, box5=30, box6=150)

	def test_journal_that_reduces_vat_due(self):
		make_journal(self.company, [(VAT, 20, 0), ("6730 - Write Off", 0, 20)], uk_vat_box="Box 1: VAT due")
		self.assert_boxes(box1=-20, box3=-20, box5=-20)

	def test_import_vat_paid_from_the_bank(self):
		make_journal(
			self.company, [(VAT, 70, 0), ("1210 - Current Account", 0, 70)], uk_vat_box="Box 4: VAT reclaimed"
		)
		self.assert_boxes(box4=70, box5=-70)

	def test_paying_hmrc_does_not_change_the_return(self):
		self.sell([1000])
		transfer = make_journal(self.company, [(VAT, 200, 0), ("2210 - VAT Payable to HMRC", 0, 200)])
		direct = make_journal(self.company, [(VAT, 10, 0), ("1210 - Current Account", 0, 10)])
		self.assert_boxes(box1=200, box3=200, box5=200, box6=1000)
		self.assertEqual({name for _, name in self.vat_return().settlements}, {transfer.name, direct.name})

	# What is left out

	def test_other_periods_drafts_and_cancelled_invoices(self):
		self.sell([1000], date="2026-06-30")
		self.sell([1000], date="2026-10-01")
		self.sell([1000], submit=False)
		self.sell([1000]).cancel()
		self.assert_boxes()
		self.assertEqual(self.vat_return().count_drafts(), 1)

	def test_first_and_last_day_are_included(self):
		self.sell([100], date="2026-07-01")
		self.sell([100], date="2026-09-30")
		self.assert_boxes(box1=40, box3=40, box5=40, box6=200)

	# A full quarter

	def test_whole_quarter(self):
		self.sell([1000.55])  # VAT 200.11
		self.sell([500, (200, "UK VAT 0%")])  # VAT 100
		self.sell([2000], "UK Domestic Reverse Charge")
		self.buy([800.80])  # VAT 160.16
		self.buy([1500], "UK Domestic Reverse Charge")  # 300 both ways
		self.buy([250], "UK Services from Abroad")  # 50 both ways
		self.assert_boxes(
			box1=650.11,  # 200.11 + 100 + 300 + 50
			box3=650.11,
			box4=510.16,  # 160.16 + 300 + 50
			box5=139.95,
			box6=3950.55,  # 1,000.55 + 700 + 2,000 + 250
			box7=2550.80,  # 800.80 + 1,500 + 250
		)
		self.assertEqual(self.vat_return().get_boxes()["6"], 3950)
		self.assertEqual(self.vat_return().get_boxes()["7"], 2550)

		# box 5 is the movement on the VAT accounts
		accounts = frappe.get_all(
			"Account", {"company": self.company.name, "account_number": ("like", "220%")}, pluck="name"
		)
		movement = sum(
			row.credit - row.debit
			for row in frappe.get_all(
				"GL Entry", {"account": ("in", accounts), "is_cancelled": 0}, ["credit", "debit"]
			)
		)
		self.assertAlmostEqual(movement, 139.95, places=2)

	def test_reports_agree(self):
		self.sell([1000])
		self.buy([250], "UK Services from Abroad")
		filters = {"company": self.company.name, "from_date": PERIOD[0], "to_date": PERIOD[1]}
		summary = {row["box"]: row["exact_amount"] for row in execute(filters)[1]}
		detail = {}
		for row in execute_detail(filters)[1]:
			if row.get("box"):
				detail[row["box"]] = detail.get(row["box"], 0) + row["amount"]
		self.assertEqual(detail, {box: summary[box] for box in ("1", "4", "6", "7")})
		only_box_7 = execute_detail({**filters, "box": "7"})[1]
		self.assertEqual({row.get("box") for row in only_box_7}, {"7", None})

	# Checks

	def test_line_without_a_treatment_is_flagged(self):
		invoice = self.sell([100], template=None)
		self.assert_boxes(box6=100)
		self.assertIn(("Sales Invoice", invoice.name), self.vat_return().unclassified)

	def test_vat_on_an_export_is_refused(self):
		invoice = self.sell([100], "UK Export of Goods", submit=False)
		invoice.taxes[0].rate = 20
		invoice.save()
		self.assertRaises(frappe.ValidationError, invoice.submit)

	def test_reverse_charge_without_its_second_row_is_refused(self):
		invoice = self.buy([100], "UK Domestic Reverse Charge", submit=False)
		invoice.set("taxes", invoice.taxes[:1])
		invoice.save()
		self.assertRaises(frappe.ValidationError, invoice.submit)

	def test_older_invoices_without_stored_treatments(self):
		self.sell([500, (200, "UK VAT 0%")])
		self.sell([600], "UK Goods from NI to the EU")
		frappe.db.sql(
			"update `tabSales Invoice` set uk_vat_treatment = null where company = %s", self.company.name
		)
		frappe.db.sql(
			"""update `tabSales Invoice Item` item join `tabSales Invoice` invoice on invoice.name = item.parent
			set item.uk_vat_treatment = null where invoice.company = %s""",
			self.company.name,
		)
		self.assert_boxes(box1=100, box3=100, box5=100, box6=1300, box8=600)
		self.assertFalse(self.vat_return().unclassified)

	def test_user_without_the_company_is_refused(self):
		email = "uk-vat-test@example.com"
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "VAT", "send_welcome_email": 0}
			)
			user.insert()
			user.add_roles("Accounts User")
		other = make_company("Test Second UK Company", "TSU")
		frappe.get_doc(
			{"doctype": "User Permission", "user": email, "allow": "Company", "for_value": other.name}
		).insert()
		with self.set_user(email):
			get_vat_return(other.name, *PERIOD)
			self.assertRaises(frappe.PermissionError, get_vat_return, self.company.name, *PERIOD)
