import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	custom_fields = {
		"Batch": [
			{
				"fieldname": "posa_batch_price",
				"label": "Price",
				"fieldtype": "Float",
				"insert_after": "manufacturing_date",
				"default": "0",
				"idx": 9,
				"precision": "",
				"length": 0,
				"non_negative": 0,
				"reqd": 0,
				"unique": 0,
				"is_virtual": 0,
				"read_only": 0,
				"mask": 0,
				"ignore_user_permissions": 0,
				"hidden": 0,
				"print_hide": 0,
				"print_hide_if_no_value": 0,
				"no_copy": 0,
				"set_only_once": 0,
				"allow_on_submit": 0,
				"in_list_view": 0,
				"in_standard_filter": 0,
				"in_global_search": 0,
				"in_preview": 0,
				"bold": 0,
				"report_hide": 0,
				"search_index": 0,
				"allow_in_quick_entry": 0,
				"allow_bulk_edit": 0,
				"ignore_xss_filter": 0,
				"translatable": 0,
				"hide_border": 0,
				"show_dashboard": 0,
				"permlevel": 0,
				"columns": 0,
				"hide_seconds": 0,
				"hide_days": 0,
				"fetch_if_empty": 0,
				"collapsible": 0,
			}
		]
	}

	create_custom_fields(custom_fields, update=True)
	frappe.clear_cache(doctype="Batch")