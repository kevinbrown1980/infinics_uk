"""UK VAT treatments, and the VAT return boxes that each one feeds.

Box rules follow HMRC VAT Notice 700/12. Boxes 1, 2 and 4 come from the ledger, so this module
only maps net values (boxes 6 to 9).
"""

STANDARD = "Standard rate"
REDUCED = "Reduced rate"
ZERO = "Zero rate"
EXEMPT = "Exempt"
OUTSIDE_SCOPE = "Outside the scope"
DOMESTIC_REVERSE_CHARGE = "Domestic reverse charge"
EXPORT_GOODS = "Export of goods"
SERVICES_TO_OVERSEAS = "Services to overseas customer"
NI_GOODS_TO_EU = "Goods from Northern Ireland to the EU"
SERVICES_FROM_ABROAD = "Services from abroad (reverse charge)"
IMPORT_POSTPONED = "Import, postponed VAT"
IMPORT_VAT_AT_BORDER = "Import, VAT paid at the border"
NI_GOODS_FROM_EU = "Goods from the EU to Northern Ireland"
NOT_RECLAIMABLE = "VAT not reclaimable"

LINE_TREATMENTS = (STANDARD, REDUCED, ZERO, EXEMPT, OUTSIDE_SCOPE)

SALES_BOXES = {
	STANDARD: ("6",),
	REDUCED: ("6",),
	ZERO: ("6",),
	EXEMPT: ("6",),
	OUTSIDE_SCOPE: (),
	DOMESTIC_REVERSE_CHARGE: ("6",),
	EXPORT_GOODS: ("6",),
	SERVICES_TO_OVERSEAS: ("6",),
	NI_GOODS_TO_EU: ("6", "8"),
}

PURCHASE_BOXES = {
	STANDARD: ("7",),
	REDUCED: ("7",),
	ZERO: ("7",),
	EXEMPT: ("7",),
	OUTSIDE_SCOPE: (),
	# the customer completes boxes 1, 4 and 7, but not box 6
	DOMESTIC_REVERSE_CHARGE: ("7",),
	# for international services the customer completes box 6 as well
	SERVICES_FROM_ABROAD: ("6", "7"),
	IMPORT_POSTPONED: ("7",),
	IMPORT_VAT_AT_BORDER: ("7",),
	NI_GOODS_FROM_EU: ("7", "9"),
	NOT_RECLAIMABLE: ("7",),
}

# A line with no treatment is still counted, and the report asks for it to be checked.
DEFAULT_BOXES = {"Sales Invoice": ("6",), "Purchase Invoice": ("7",)}

# These describe the whole invoice, so they override the treatment of each line.
WHOLE_INVOICE = frozenset(
	{
		OUTSIDE_SCOPE,
		DOMESTIC_REVERSE_CHARGE,
		EXPORT_GOODS,
		SERVICES_TO_OVERSEAS,
		NI_GOODS_TO_EU,
		SERVICES_FROM_ABROAD,
		IMPORT_POSTPONED,
		IMPORT_VAT_AT_BORDER,
		NI_GOODS_FROM_EU,
		NOT_RECLAIMABLE,
	}
)

# VAT account roles, held in UK VAT Settings
VAT = "VAT"
VAT_ON_SALES = "VAT on sales"
VAT_ON_PURCHASES = "VAT on purchases"
REVERSE_CHARGE_DUE = "Reverse charge VAT due"
POSTPONED_IMPORT_DUE = "Postponed import VAT due"
NI_ACQUISITION_DUE = "VAT due on EU goods into Northern Ireland"
IRRECOVERABLE = "Irrecoverable VAT"
HMRC_PAYABLE = "VAT payable to HMRC"

RETURN_ROLES = (
	VAT,
	VAT_ON_SALES,
	VAT_ON_PURCHASES,
	REVERSE_CHARGE_DUE,
	POSTPONED_IMPORT_DUE,
	NI_ACQUISITION_DUE,
)

# On these purchases we charge ourselves the VAT, then reclaim it on the same invoice.
SELF_CHARGED = {
	DOMESTIC_REVERSE_CHARGE: REVERSE_CHARGE_DUE,
	SERVICES_FROM_ABROAD: REVERSE_CHARGE_DUE,
	IMPORT_POSTPONED: POSTPONED_IMPORT_DUE,
	NI_GOODS_FROM_EU: NI_ACQUISITION_DUE,
}


def is_purchase(doctype: str) -> bool:
	return doctype in ("Purchase Invoice", "Purchase Order", "Purchase Receipt", "Supplier Quotation")


def get_net_boxes(doctype: str, treatment: str | None) -> tuple:
	boxes = PURCHASE_BOXES if is_purchase(doctype) else SALES_BOXES
	return boxes.get(
		treatment, DEFAULT_BOXES["Purchase Invoice" if is_purchase(doctype) else "Sales Invoice"]
	)


def charges_no_vat(doctype: str, treatment: str | None) -> bool:
	"""True when the invoice must not carry any amount in the VAT accounts."""
	if treatment not in WHOLE_INVOICE:
		return False
	return not (is_purchase(doctype) and treatment in SELF_CHARGED)


def treatment_from_rate(rate: float) -> str | None:
	if rate == 20:
		return STANDARD
	if rate > 0:
		return REDUCED
	return None
