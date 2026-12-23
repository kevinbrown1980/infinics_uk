"""Builds the nine boxes of a UK VAT return.

Boxes 1, 2 and 4 come from the general ledger, so they always agree with the VAT accounts.
Boxes 6 to 9 come from the lines of submitted invoices. This is standard (invoice) accounting only.
"""

import math
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, getdate

from infinics_uk.vat.accounts import get_accounts_by_role, get_return_accounts, is_uk_vat_company
from infinics_uk.vat.invoice import get_line_treatment, get_template_details
from infinics_uk.vat.treatments import (
	HMRC_PAYABLE,
	IRRECOVERABLE,
	NI_ACQUISITION_DUE,
	POSTPONED_IMPORT_DUE,
	REVERSE_CHARGE_DUE,
	VAT_ON_PURCHASES,
	VAT_ON_SALES,
	get_net_boxes,
)

BOX_1 = "1"
BOX_2 = "2"
BOX_4 = "4"

ROLE_BOXES = {
	VAT_ON_SALES: BOX_1,
	REVERSE_CHARGE_DUE: BOX_1,
	POSTPONED_IMPORT_DUE: BOX_1,
	NI_ACQUISITION_DUE: BOX_2,
	VAT_ON_PURCHASES: BOX_4,
}
VOUCHER_BOXES = {
	"Sales Invoice": BOX_1,
	"POS Invoice": BOX_1,
	"Purchase Invoice": BOX_4,
	"Expense Claim": BOX_4,
}


class VATReturn:
	def __init__(self, company: str, from_date: str, to_date: str):
		self.company = company
		self.from_date = getdate(from_date)
		self.to_date = getdate(to_date)
		self.entries: list[frappe._dict] = []
		self.settlements: set[tuple] = set()
		self.unclassified: dict[tuple, float] = defaultdict(float)
		self.vat_without_net: set[tuple] = set()

	def run(self) -> "VATReturn":
		self.validate()
		self.add_vat_entries()
		self.add_invoice_values("Sales Invoice")
		self.add_invoice_values("Purchase Invoice")
		self.add_journal_values()
		self.entries.sort(key=lambda row: (row.box, row.posting_date, row.voucher_no))
		return self

	def validate(self):
		if not self.company:
			frappe.throw(_("Choose a company"))

		frappe.has_permission("Company", doc=self.company, throw=True)

		if self.from_date > self.to_date:
			frappe.throw(_("The from date must be before the to date"))

		if not is_uk_vat_company(self.company):
			frappe.throw(
				_("UK VAT is not set up for {0}. Create its UK VAT Settings record first.").format(
					frappe.bold(self.company)
				)
			)

	def add(self, box, amount, **details):
		if flt(amount, 2):
			self.entries.append(frappe._dict(box=box, amount=flt(amount, 2), **details))

	# Boxes 1, 2 and 4

	def add_vat_entries(self):
		accounts = get_return_accounts(self.company)
		rows = self.get_ledger_rows(accounts)
		journal_boxes = self.get_journal_boxes(rows)
		# choosing a box on a journal says that it belongs on the return
		self.settlements = {
			(voucher_type, voucher_no)
			for voucher_type, voucher_no in self.find_settlements(rows, accounts)
			if voucher_no not in journal_boxes
		}

		for row in rows:
			key = (row.voucher_type, row.voucher_no)
			if key in self.settlements:
				continue

			credit = flt(row.credit) - flt(row.debit)
			box = (
				ROLE_BOXES.get(accounts[row.account])
				or VOUCHER_BOXES.get(row.voucher_type)
				or journal_boxes.get(row.voucher_no)
				or (BOX_1 if credit > 0 else BOX_4)
			)
			self.add(
				box,
				-credit if box == BOX_4 else credit,
				posting_date=row.posting_date,
				voucher_type=row.voucher_type,
				voucher_no=row.voucher_no,
				account=row.account,
				party=row.against,
			)
			if row.voucher_type not in ("Sales Invoice", "Purchase Invoice"):
				self.vat_without_net.add(key)

	def get_ledger_rows(self, accounts: dict[str, str]) -> list[frappe._dict]:
		if not accounts:
			return []

		gl = frappe.qb.DocType("GL Entry")
		return (
			frappe.qb.from_(gl)
			.select(
				gl.posting_date, gl.voucher_type, gl.voucher_no, gl.account, gl.debit, gl.credit, gl.against
			)
			.where(gl.company == self.company)
			.where(gl.account.isin(list(accounts)))
			.where(gl.posting_date[self.from_date : self.to_date])
			.where(gl.is_cancelled == 0)
			.where(gl.is_opening != "Yes")
			.where(gl.voucher_type != "Period Closing Voucher")
			.run(as_dict=True)
		)

	def find_settlements(self, rows, accounts) -> set[tuple]:
		"""Vouchers that only move the VAT balance: to HMRC, to the bank or between VAT accounts."""
		vouchers = {row.voucher_no for row in rows if row.voucher_type in ("Journal Entry", "Payment Entry")}
		if not vouchers:
			return set()

		gl = frappe.qb.DocType("GL Entry")
		account = frappe.qb.DocType("Account")
		legs = (
			frappe.qb.from_(gl)
			.join(account)
			.on(account.name == gl.account)
			.select(gl.voucher_type, gl.voucher_no, gl.account, account.account_type)
			.where(gl.company == self.company)
			.where(gl.voucher_no.isin(list(vouchers)))
			.where(gl.voucher_type.isin(["Journal Entry", "Payment Entry"]))
			.where(gl.is_cancelled == 0)
			.run(as_dict=True)
		)
		hmrc = set(get_accounts_by_role(self.company).get(HMRC_PAYABLE, []))
		candidates = {(leg.voucher_type, leg.voucher_no) for leg in legs}
		trading = {
			(leg.voucher_type, leg.voucher_no)
			for leg in legs
			if leg.account not in accounts
			and leg.account not in hmrc
			and leg.account_type not in ("Bank", "Cash")
		}
		return candidates - trading

	def get_journal_boxes(self, rows) -> dict[str, str]:
		journals = {row.voucher_no for row in rows if row.voucher_type == "Journal Entry"}
		if not journals:
			return {}

		chosen = frappe.get_all(
			"Journal Entry",
			filters={"name": ("in", list(journals)), "uk_vat_box": ("is", "set")},
			fields=["name", "uk_vat_box"],
		)
		return {row.name: BOX_1 if row.uk_vat_box.startswith("Box 1") else BOX_4 for row in chosen}

	# Boxes 6 to 9

	def add_invoice_values(self, doctype: str):
		is_sales = doctype == "Sales Invoice"
		party = "customer" if is_sales else "supplier"
		invoices = frappe.get_all(
			doctype,
			filters={
				"company": self.company,
				"docstatus": 1,
				"is_opening": ("!=", "Yes"),
				"posting_date": ("between", [self.from_date, self.to_date]),
			},
			fields=[
				"name",
				"posting_date",
				"company",
				"net_total",
				"taxes_and_charges",
				"uk_vat_treatment",
				"represents_company",
				f"{party}_name as party",
			],
		)
		# stock moved within the company is not a supply
		invoices = [row for row in invoices if row.represents_company != self.company]
		if not invoices:
			return

		names = [row.name for row in invoices]
		items = self.group_children(
			f"{doctype} Item",
			names,
			["base_net_amount", "uk_vat_treatment", "item_tax_template", "item_tax_rate"],
		)
		tax_fields = [
			"account_head",
			"charge_type",
			"rate",
			"tax_amount",
			"base_tax_amount_after_discount_amount",
			"is_tax_withholding_account",
		]
		if not is_sales:
			tax_fields += ["add_deduct_tax", "category"]
		taxes = self.group_children(
			"Sales Taxes and Charges" if is_sales else "Purchase Taxes and Charges",
			names,
			tax_fields,
			doctype,
		)
		vat_accounts = {account for role in get_accounts_by_role(self.company).values() for account in role}

		for invoice in invoices:
			invoice.doctype = doctype
			invoice.taxes = taxes.get(invoice.name, [])
			self.add_invoice(invoice, items.get(invoice.name, []), vat_accounts)

	def group_children(self, doctype, parents, fields, parenttype=None) -> dict[str, list]:
		filters = {"parent": ("in", parents)}
		if parenttype:
			filters["parenttype"] = parenttype

		grouped = defaultdict(list)
		for row in frappe.get_all(doctype, filters=filters, fields=["parent", *fields], order_by="idx"):
			grouped[row.parent].append(row)
		return grouped

	def add_invoice(self, invoice, items, vat_accounts):
		header = invoice.uk_vat_treatment or get_template_details(invoice)[0]
		totals = defaultdict(float)
		for item in items:
			treatment = item.uk_vat_treatment or get_line_treatment(invoice, item, header)
			totals[treatment] += flt(item.base_net_amount)

		# carriage and similar charges typed into the tax table are part of the net value
		for row in invoice.taxes:
			if (
				row.account_head in vat_accounts
				or row.is_tax_withholding_account
				or row.category == "Valuation"
			):
				continue
			sign = -1 if row.add_deduct_tax == "Deduct" else 1
			totals[header] += sign * flt(row.base_tax_amount_after_discount_amount)

		for treatment, net in totals.items():
			if not treatment and flt(net, 2):
				self.unclassified[(invoice.doctype, invoice.name)] += net
			for box in get_net_boxes(invoice.doctype, treatment):
				self.add(
					box,
					net,
					posting_date=invoice.posting_date,
					voucher_type=invoice.doctype,
					voucher_no=invoice.name,
					treatment=treatment,
					party=invoice.party,
				)

	def add_journal_values(self):
		journals = frappe.get_all(
			"Journal Entry",
			filters={
				"company": self.company,
				"docstatus": 1,
				"is_opening": ("!=", "Yes"),
				"posting_date": ("between", [self.from_date, self.to_date]),
			},
			or_filters={"uk_vat_net_sales": ("!=", 0), "uk_vat_net_purchases": ("!=", 0)},
			fields=["name", "posting_date", "uk_vat_net_sales", "uk_vat_net_purchases", "title"],
		)
		for journal in journals:
			self.vat_without_net.discard(("Journal Entry", journal.name))
			for box, amount in (("6", journal.uk_vat_net_sales), ("7", journal.uk_vat_net_purchases)):
				self.add(
					box,
					amount,
					posting_date=journal.posting_date,
					voucher_type="Journal Entry",
					voucher_no=journal.name,
					party=journal.title,
				)

	# Results

	def get_exact_boxes(self) -> dict[str, float]:
		"""Every box to the penny."""
		boxes = {str(number): 0.0 for number in range(1, 10)}
		for entry in self.entries:
			boxes[entry.box] += entry.amount

		boxes = {box: flt(amount, 2) for box, amount in boxes.items()}
		boxes["3"] = flt(boxes["1"] + boxes["2"], 2)
		boxes["5"] = flt(boxes["3"] - boxes["4"], 2)
		return boxes

	def get_boxes(self) -> dict[str, float]:
		"""The figures for the return. Boxes 6 to 9 are in whole pounds, with the pence dropped."""
		return {
			box: math.trunc(amount) if box in "6789" else amount
			for box, amount in self.get_exact_boxes().items()
		}

	def count_drafts(self) -> int:
		return sum(
			frappe.db.count(
				doctype,
				{
					"company": self.company,
					"docstatus": 0,
					"posting_date": ("between", [self.from_date, self.to_date]),
				},
			)
			for doctype in ("Sales Invoice", "Purchase Invoice")
		)


def get_vat_return(company: str, from_date: str, to_date: str) -> VATReturn:
	return VATReturn(company, from_date, to_date).run()
