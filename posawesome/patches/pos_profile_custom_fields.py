"""Make POS Profile carry the complete POS Awesome configuration form.

POS Awesome stores all of its settings on POS Profile as Custom Fields: the
section and column breaks that lay the form out, the pricing switches (rate and
item-discount editing), payments, offline mode and the rest. Those rows used to
be installed ad hoc by older releases, so a site could end up with a partial
form: missing section breaks, fields nobody could see, or a field order that
no longer matched the fields.

This patch recreates every POS Awesome field on POS Profile, in order, and
repairs the ``POS Profile-main-field_order`` property setter. It only creates
what is missing and only adds missing names to the order, so an existing site's
own layout and settings are left alone.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


# Every field POS Awesome adds to POS Profile, in form order. Section and column
# breaks are included: they are Custom Fields too, and without them the settings
# render as one long undifferentiated list.
POS_PROFILE_CUSTOM_FIELDS = [
	{
		"fieldname": "posa_invoice_naming_series",
		"label": "POS Invoice Naming Series",
		"fieldtype": "Select",
		"options": "\nSINV-BWN.YY.###\nSINV-AML.YY.###\nSINV-BST.YY.###\nSINV-CHK.YY.###\nSINV-DNK.YY.###\nSINV-ITR.YY.###\nSINV-PLY.YY.###\nREP.YY.###\nSER.YY.###\nC1/.YY.###\nC2/.YY.###\nSINV-.YY.-\nSRET-.YY.-\nPOSINV-.YY.-\nSIN-REP-.YY.-\nACC-SINV-.YYYY.-\nACC-SINV-RET-.YYYY.-",
		"insert_after": "warehouse",
		"reqd": 1,
	},
	{
		"fieldname": "branch",
		"label": "Branch",
		"fieldtype": "Link",
		"options": "Branch",
		"insert_after": "dimension_col_break",
		"reqd": 1,
	},
	{
		"fieldname": "custom_paytm_machine",
		"label": "Paytm Machine",
		"fieldtype": "Section Break",
		"insert_after": "project",
	},
	{
		"fieldname": "paytm_mid",
		"label": "Paytm MID",
		"fieldtype": "Data",
		"insert_after": "custom_paytm_machine",
	},
	{
		"fieldname": "paytm_tid",
		"label": "Paytm TID",
		"fieldtype": "Data",
		"insert_after": "paytm_mid",
	},
	{
		"fieldname": "device_id",
		"label": "Device ID",
		"fieldtype": "Data",
		"insert_after": "paytm_tid",
	},
	{
		"fieldname": "merchant_key",
		"label": "Merchant Key",
		"fieldtype": "Data",
		"insert_after": "paytm_tid",
	},
	{
		"fieldname": "posa_pos_awesome_settings",
		"label": "POS Awesome Settings",
		"fieldtype": "Section Break",
		"insert_after": "accounting_tab",
		"collapsible": 1,
	},
	{
		"fieldname": "posa_cash_mode_of_payment",
		"label": "Cash Mode of Payment",
		"fieldtype": "Link",
		"options": "Mode of Payment",
		"insert_after": "posa_pos_awesome_settings",
		"description": "For POS Closing Shift Payment Reconciliation",
	},
	{
		"fieldname": "posa_allow_delete",
		"label": "Auto Delete Draft Invoice",
		"fieldtype": "Check",
		"insert_after": "posa_cash_mode_of_payment",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_user_to_edit_rate",
		"label": "Allow user to edit Rate",
		"fieldtype": "Check",
		"insert_after": "posa_allow_delete",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_user_to_edit_additional_discount",
		"label": "Allow user to edit Additional Discount",
		"fieldtype": "Check",
		"insert_after": "posa_allow_user_to_edit_rate",
	},
	{
		"fieldname": "posa_use_percentage_discount",
		"label": "Use Percentage Discount",
		"fieldtype": "Check",
		"insert_after": "posa_allow_user_to_edit_additional_discount",
		"depends_on": "posa_allow_user_to_edit_additional_discount",
		"default": "0",
	},
	{
		"fieldname": "posa_max_discount_allowed",
		"label": "Max Discount Percentage Allowed ",
		"fieldtype": "Float",
		"insert_after": "posa_use_percentage_discount",
		"default": "0",
	},
	{
		"fieldname": "posa_scale_barcode_start",
		"label": "Scale Barcode Start With",
		"fieldtype": "Int",
		"insert_after": "posa_max_discount_allowed",
		"default": "221",
		"description": "It is best not to use more than four numbers",
	},
	{
		"fieldname": "posa_allow_change_posting_date",
		"label": "Allow Change Posting Date",
		"fieldtype": "Check",
		"insert_after": "posa_scale_barcode_start",
	},
	{
		"fieldname": "posa_default_card_view",
		"label": "Default Card View",
		"fieldtype": "Check",
		"insert_after": "posa_allow_change_posting_date",
	},
	{
		"fieldname": "posa_default_sales_order",
		"label": "Default Sales Order",
		"fieldtype": "Check",
		"insert_after": "posa_default_card_view",
	},
	{
		"fieldname": "posa_allow_loyalty_redemption",
		"label": "Allow Loyalty Redemption",
		"fieldtype": "Check",
		"insert_after": "posa_default_sales_order",
		"default": "0",
		"description": "Allow customers to redeem loyalty points for discounts on sales.",
	},
	{
		"fieldname": "posa_col_1",
		"fieldtype": "Column Break",
		"insert_after": "posa_allow_loyalty_redemption",
	},
	{
		"fieldname": "posa_allow_user_to_edit_item_discount",
		"label": "Allow User to Edit Item Discount",
		"fieldtype": "Check",
		"insert_after": "posa_col_1",
	},
	{
		"fieldname": "posa_display_items_in_stock",
		"label": "Hide Unavailable Items",
		"fieldtype": "Check",
		"insert_after": "posa_allow_user_to_edit_item_discount",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_partial_payment",
		"label": "Allow Partial Payment",
		"fieldtype": "Check",
		"insert_after": "posa_display_items_in_stock",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_credit_sale",
		"label": "Allow Credit Sale",
		"fieldtype": "Check",
		"insert_after": "posa_allow_partial_payment",
		"depends_on": "posa_allow_partial_payment",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_return",
		"label": "Allow Return",
		"fieldtype": "Check",
		"insert_after": "posa_allow_credit_sale",
	},
	{
		"fieldname": "posa_apply_customer_discount",
		"label": "Apply Customer Discount",
		"fieldtype": "Check",
		"insert_after": "posa_allow_return",
		"default": "0",
	},
	{
		"fieldname": "use_cashback",
		"label": "Use Cashback",
		"fieldtype": "Check",
		"insert_after": "posa_apply_customer_discount",
		"default": "0",
	},
	{
		"fieldname": "use_customer_credit",
		"label": "Use Customer Credit",
		"fieldtype": "Check",
		"insert_after": "use_cashback",
		"default": "0",
	},
	{
		"fieldname": "posa_hide_closing_shift",
		"label": "Hide Close Shift",
		"fieldtype": "Check",
		"insert_after": "use_customer_credit",
	},
	{
		"fieldname": "posa_auto_set_batch",
		"label": "Auto Set Batch",
		"fieldtype": "Check",
		"insert_after": "posa_hide_closing_shift",
	},
	{
		"fieldname": "posa_display_item_code",
		"label": "Display Item Code",
		"fieldtype": "Check",
		"insert_after": "posa_auto_set_batch",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_zero_rated_items",
		"label": "Allow Zero Rated Items",
		"fieldtype": "Check",
		"insert_after": "posa_display_item_code",
	},
	{
		"fieldname": "hide_expected_amount",
		"label": "Hide Expected Amount",
		"fieldtype": "Check",
		"insert_after": "posa_allow_zero_rated_items",
	},
	{
		"fieldname": "posa_column_break_112",
		"fieldtype": "Column Break",
		"insert_after": "hide_expected_amount",
	},
	{
		"fieldname": "posa_allow_sales_order",
		"label": "Allow Create Sales Order",
		"fieldtype": "Check",
		"insert_after": "posa_column_break_112",
	},
	{
		"fieldname": "posa_show_template_items",
		"label": "Show Template Items",
		"fieldtype": "Check",
		"insert_after": "posa_allow_sales_order",
	},
	{
		"fieldname": "posa_hide_variants_items",
		"label": "Hide Variants Items",
		"fieldtype": "Check",
		"insert_after": "posa_show_template_items",
		"depends_on": "posa_show_template_items",
	},
	{
		"fieldname": "posa_fetch_coupon",
		"label": "Auto Fetch Coupon Gifts",
		"fieldtype": "Check",
		"insert_after": "posa_hide_variants_items",
	},
	{
		"fieldname": "posa_allow_customer_purchase_order",
		"label": "Allow Customer Purchase Order",
		"fieldtype": "Check",
		"insert_after": "posa_fetch_coupon",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_print_last_invoice",
		"label": "Allow Print Last Invoice",
		"fieldtype": "Check",
		"insert_after": "posa_allow_customer_purchase_order",
		"default": "0",
	},
	{
		"fieldname": "posa_display_additional_notes",
		"label": "Display Additional Notes",
		"fieldtype": "Check",
		"insert_after": "posa_allow_print_last_invoice",
	},
	{
		"fieldname": "posa_allow_write_off_change",
		"label": "Allow Write Off Change",
		"fieldtype": "Check",
		"insert_after": "posa_display_additional_notes",
	},
	{
		"fieldname": "posa_new_line",
		"label": "Allow add New Items on New Line",
		"fieldtype": "Check",
		"insert_after": "posa_allow_write_off_change",
		"default": "0",
	},
	{
		"fieldname": "posa_input_qty",
		"label": "Use QTY Input",
		"fieldtype": "Check",
		"insert_after": "posa_new_line",
		"default": "0",
	},
	{
		"fieldname": "posa_allow_print_draft_invoices",
		"label": "Allow Print Draft Invoices",
		"fieldtype": "Check",
		"insert_after": "posa_input_qty",
	},
	{
		"fieldname": "posa_use_delivery_charges",
		"label": "Use Delivery Charges",
		"fieldtype": "Check",
		"insert_after": "posa_allow_print_draft_invoices",
	},
	{
		"fieldname": "posa_auto_set_delivery_charges",
		"label": "Auto Set Delivery Charges",
		"fieldtype": "Check",
		"insert_after": "posa_use_delivery_charges",
	},
	{
		"fieldname": "posa_allow_duplicate_customer_names",
		"label": "Allow Duplicate Customer Names",
		"fieldtype": "Check",
		"insert_after": "posa_auto_set_delivery_charges",
	},
	{
		"fieldname": "pos_awesome_payments",
		"label": "POS Awesome Payments",
		"fieldtype": "Section Break",
		"insert_after": "posa_allow_duplicate_customer_names",
		"collapsible": 1,
	},
	{
		"fieldname": "posa_use_pos_awesome_payments",
		"label": "Use POS Awesome Payments",
		"fieldtype": "Check",
		"insert_after": "pos_awesome_payments",
	},
	{
		"fieldname": "column_break_uolvm",
		"fieldtype": "Column Break",
		"insert_after": "posa_use_pos_awesome_payments",
	},
	{
		"fieldname": "posa_allow_make_new_payments",
		"label": "Allow Make New Payments",
		"fieldtype": "Check",
		"insert_after": "column_break_uolvm",
		"depends_on": "posa_use_pos_awesome_payments",
		"default": "1",
	},
	{
		"fieldname": "posa_allow_reconcile_payments",
		"label": "Allow Reconcile Payments",
		"fieldtype": "Check",
		"insert_after": "posa_allow_make_new_payments",
		"depends_on": "posa_use_pos_awesome_payments",
		"default": "1",
	},
	{
		"fieldname": "posa_allow_mpesa_reconcile_payments",
		"label": "Allow Mpesa Reconcile Payments",
		"fieldtype": "Check",
		"insert_after": "posa_allow_reconcile_payments",
		"depends_on": "posa_use_pos_awesome_payments",
	},
	{
		"fieldname": "posa_pos_awesome_advance_settings",
		"label": "POS Awesome Advance Settings",
		"fieldtype": "Section Break",
		"insert_after": "posa_allow_mpesa_reconcile_payments",
		"collapsible": 1,
	},
	{
		"fieldname": "posa_allow_submissions_in_background_job",
		"label": "Allow Submissions in background job",
		"fieldtype": "Check",
		"insert_after": "posa_pos_awesome_advance_settings",
		"description": "Send invoice to submit after printing",
	},
	{
		"fieldname": "posa_search_serial_no",
		"label": "Search by Serial Number",
		"fieldtype": "Check",
		"insert_after": "posa_allow_submissions_in_background_job",
	},
	{
		"fieldname": "posa_search_batch_no",
		"label": "Search by Batch Number",
		"fieldtype": "Check",
		"insert_after": "posa_search_serial_no",
	},
	{
		"fieldname": "posa_tax_inclusive",
		"label": "Tax Inclusive",
		"fieldtype": "Check",
		"insert_after": "posa_search_batch_no",
		"default": "1",
	},
	{
		"fieldname": "column_break_dqsba",
		"fieldtype": "Column Break",
		"insert_after": "posa_tax_inclusive",
	},
	{
		"fieldname": "posa_local_storage",
		"label": "Use Browser Local Storage",
		"fieldtype": "Check",
		"insert_after": "column_break_dqsba",
		"default": "1",
	},
	{
		"fieldname": "posa_use_server_cache",
		"label": "Use Server Cache",
		"fieldtype": "Check",
		"insert_after": "posa_local_storage",
		"default": "0",
		"description": "Use Redis cache on the server to speedup initial loads of POS Awesome ",
	},
	{
		"fieldname": "posa_server_cache_duration",
		"label": "Server Cache Duration",
		"fieldtype": "Int",
		"insert_after": "posa_use_server_cache",
		"depends_on": "posa_use_server_cache",
		"default": "30",
		"non_negative": 1,
		"description": "Cache the values for n minutes",
	},
	{
		"fieldname": "column_break_anyol",
		"fieldtype": "Column Break",
		"insert_after": "posa_server_cache_duration",
	},
	{
		"fieldname": "pose_use_limit_search",
		"label": "Use Limit Search",
		"fieldtype": "Check",
		"insert_after": "column_break_anyol",
		"description": "Use Search Limit for Items",
	},
	{
		"fieldname": "posa_search_limit",
		"label": "Search Limit Number",
		"fieldtype": "Int",
		"insert_after": "pose_use_limit_search",
		"depends_on": "pose_use_limit_search",
		"mandatory_depends_on": "pose_use_limit_search",
		"default": "500",
		"non_negative": 1,
		"description": "Search Limit for Items\\nFor best performance keep this under 1500",
	},
	{
		"fieldname": "posa_offline_section",
		"label": "Offline Mode",
		"fieldtype": "Section Break",
		"insert_after": "posa_server_cache_duration",
		"collapsible": 1,
	},
	{
		"fieldname": "posa_allow_offline_mode",
		"label": "Allow Offline Mode",
		"fieldtype": "Check",
		"insert_after": "posa_offline_section",
		"default": "0",
		"description": "Cache the catalog on the terminal and keep taking sales while the network is down. Queued invoices sync when the connection returns.",
	},
	{
		"fieldname": "posa_offline_cache_ttl",
		"label": "Offline Cache Refresh (minutes)",
		"fieldtype": "Int",
		"insert_after": "posa_allow_offline_mode",
		"depends_on": "eval:doc.posa_allow_offline_mode",
		"default": "60",
	},
	{
		"fieldname": "posa_offline_column_break",
		"fieldtype": "Column Break",
		"insert_after": "posa_offline_cache_ttl",
	},
	{
		"fieldname": "posa_offline_max_queue",
		"label": "Max Queued Invoices",
		"fieldtype": "Int",
		"insert_after": "posa_offline_column_break",
		"depends_on": "eval:doc.posa_allow_offline_mode",
		"default": "200",
		"description": "Stop accepting offline sales once this many invoices are waiting to sync.",
	},
	{
		"fieldname": "posa_credit_section",
		"label": "Credit Sale (Workflow)",
		"fieldtype": "Section Break",
		"insert_after": "posa_offline_max_queue",
		"collapsible": 1,
	},
	{
		"fieldname": "custom_allow_select_sales_order",
		"label": "Allow Select Sales Order",
		"fieldtype": "Check",
		"insert_after": "posa_credit_section",
	},
]


# Standard and custom fieldnames in the order the POS Profile form shows them.
# Anything not in this list is let through untouched: Frappe merges custom fields
# into the order through their own ``insert_after``, so fields from other apps
# keep their place.
POS_PROFILE_FIELD_ORDER = [
	"company",
	"customer",
	"country",
	"disabled",
	"column_break_9",
	"warehouse",
	"posa_invoice_naming_series",
	"company_address",
	"accounting_dimensions_section",
	"cost_center",
	"dimension_col_break",
	"branch",
	"project",
	"custom_paytm_machine",
	"paytm_mid",
	"paytm_tid",
	"device_id",
	"merchant_key",
	"accounting_tab",
	"posa_pos_awesome_settings",
	"posa_cash_mode_of_payment",
	"posa_allow_delete",
	"posa_allow_user_to_edit_rate",
	"posa_allow_user_to_edit_additional_discount",
	"posa_use_percentage_discount",
	"posa_max_discount_allowed",
	"posa_scale_barcode_start",
	"posa_allow_change_posting_date",
	"posa_default_card_view",
	"posa_default_sales_order",
	"posa_allow_loyalty_redemption",
	"posa_col_1",
	"posa_allow_user_to_edit_item_discount",
	"posa_display_items_in_stock",
	"posa_allow_partial_payment",
	"posa_allow_credit_sale",
	"posa_allow_return",
	"posa_apply_customer_discount",
	"use_cashback",
	"use_customer_credit",
	"posa_hide_closing_shift",
	"posa_auto_set_batch",
	"posa_display_item_code",
	"posa_allow_zero_rated_items",
	"hide_expected_amount",
	"posa_column_break_112",
	"posa_allow_sales_order",
	"posa_show_template_items",
	"posa_hide_variants_items",
	"posa_fetch_coupon",
	"posa_allow_customer_purchase_order",
	"posa_allow_print_last_invoice",
	"posa_display_additional_notes",
	"posa_allow_write_off_change",
	"posa_new_line",
	"posa_input_qty",
	"posa_allow_print_draft_invoices",
	"posa_use_delivery_charges",
	"posa_auto_set_delivery_charges",
	"posa_allow_duplicate_customer_names",
	"pos_awesome_payments",
	"posa_use_pos_awesome_payments",
	"column_break_uolvm",
	"posa_allow_make_new_payments",
	"posa_allow_reconcile_payments",
	"posa_allow_mpesa_reconcile_payments",
	"posa_pos_awesome_advance_settings",
	"posa_allow_submissions_in_background_job",
	"posa_search_serial_no",
	"posa_search_batch_no",
	"posa_tax_inclusive",
	"column_break_dqsba",
	"posa_local_storage",
	"posa_use_server_cache",
	"posa_server_cache_duration",
	"column_break_anyol",
	"pose_use_limit_search",
	"posa_search_limit",
	"posa_offline_section",
	"posa_allow_offline_mode",
	"posa_offline_cache_ttl",
	"posa_offline_column_break",
	"posa_offline_max_queue",
	"posa_credit_section",
	"custom_allow_select_sales_order",
	"section_break_11",
	"payments",
	"set_grand_total_to_default_mop",
	"price_list_and_currency_section",
	"currency",
	"column_break_bptt",
	"selling_price_list",
	"write_off_section",
	"write_off_account",
	"column_break_ukpz",
	"write_off_cost_center",
	"column_break_pkca",
	"write_off_limit",
	"income_and_expense_account",
	"income_account",
	"column_break_byzk",
	"expense_account",
	"taxes_section",
	"taxes_and_charges",
	"column_break_cjpp",
	"tax_category",
	"section_break_19",
	"account_for_change_amount",
	"disable_rounded_total",
	"column_break_23",
	"apply_discount_on",
	"allow_partial_payment",
	"pos_configurations_tab",
	"section_break_14",
	"action_on_new_invoice",
	"validate_stock_on_save",
	"column_break_16",
	"update_stock",
	"ignore_pricing_rule",
	"print_receipt_on_order_complete",
	"pos_item_selector_section",
	"hide_images",
	"column_break_rpny",
	"hide_unavailable_items",
	"column_break_stcl",
	"auto_add_item_to_cart",
	"pos_item_details_section",
	"allow_rate_change",
	"column_break_hwfg",
	"allow_discount_change",
	"section_break_15",
	"applicable_for_users",
	"section_break_23",
	"item_groups",
	"column_break_25",
	"customer_groups",
	"more_info_tab",
	"section_break_16",
	"print_format",
	"letter_head",
	"column_break0",
	"tc_name",
	"select_print_heading",
	"utm_analytics_section",
	"utm_source",
	"column_break_tvls",
	"utm_campaign",
	"column_break_xygw",
	"utm_medium",
]


def execute():
	ensure_pos_profile_fields()
	frappe.db.commit()


def ensure_pos_profile_fields():
	"""Make the POS Profile form complete. Returns the number of fields created.

	Safe to call on every migrate: only missing rows and missing field-order
	names are written.
	"""
	if not frappe.db.exists("DocType", "POS Profile"):
		print("SKIPPED POS Profile: DocType not found")
		return 0

	created = _create_missing_fields()
	_ensure_field_order()

	frappe.clear_cache(doctype="POS Profile")
	print(f"POS Profile custom fields: {created} created")
	return created


def _create_missing_fields():
	"""Insert only the fields the site does not have, in definition order so each
	``insert_after`` already exists when its field is created."""
	meta = frappe.get_meta("POS Profile", cached=False)
	standard = {df.fieldname for df in meta.fields if not df.get("is_custom_field")}
	existing = set(
		frappe.get_all("Custom Field", filters={"dt": "POS Profile"}, pluck="fieldname")
	)

	missing = [
		{**field, "module": "POSAwesome", "is_system_generated": 0}
		for field in POS_PROFILE_CUSTOM_FIELDS
		if field["fieldname"] not in existing and field["fieldname"] not in standard
	]
	if not missing:
		return 0

	create_custom_fields({"POS Profile": missing}, ignore_validate=True, update=False)
	return len(missing)


def _ensure_field_order():
	"""Add the POS Awesome fields a field_order property setter is missing.

	A name that is absent from the setter is appended at the end of the form by
	Frappe's own merge, which pushes settings below unrelated sections. Adding the
	missing names in canonical order keeps the form readable without discarding
	the order an administrator may have customised.
	"""
	meta = frappe.get_meta("POS Profile", cached=False)
	existing = {df.fieldname for df in meta.fields}

	current = _current_field_order()
	merged = _merge_order(current, POS_PROFILE_FIELD_ORDER)
	order = [fieldname for fieldname in merged if fieldname in existing]
	if order == current:
		return

	values = {
		"doctype": "Property Setter",
		"doctype_or_field": "DocType",
		"doc_type": "POS Profile",
		"property": "field_order",
		"property_type": "Data",
		"value": json.dumps(order),
	}

	name = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "POS Profile", "property": "field_order", "doctype_or_field": "DocType"},
	)
	if name:
		doc = frappe.get_doc("Property Setter", name)
		doc.value = values["value"]
		doc.save(ignore_permissions=True)
	else:
		frappe.get_doc(values).insert(ignore_permissions=True)


def _current_field_order():
	value = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "POS Profile", "property": "field_order", "doctype_or_field": "DocType"},
		"value",
	)
	try:
		return json.loads(value) if value else []
	except (TypeError, ValueError):
		return []


def _merge_order(current, canonical):
	"""Keep the current order, slotting canonical names in after their neighbour."""
	merged = [fieldname for fieldname in current if isinstance(fieldname, str)]
	for position, fieldname in enumerate(canonical):
		if fieldname in merged:
			continue
		anchor = next(
			(previous for previous in reversed(canonical[:position]) if previous in merged),
			None,
		)
		if anchor is None:
			merged.insert(0, fieldname)
		else:
			merged.insert(merged.index(anchor) + 1, fieldname)
	return merged
