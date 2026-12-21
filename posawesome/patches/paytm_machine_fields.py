import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    custom_fields = {
        "POS Profile": [
            {
                "fieldname": "paytm_mid",
                "label": "Paytm MID",
                "fieldtype": "Data",
                "insert_after": "custom_paytm_machine",
                "is_system_generated": 0,
            },
            {
                "fieldname": "paytm_tid",
                "label": "Paytm TID",
                "fieldtype": "Data",
                "insert_after": "paytm_mid",
                "is_system_generated": 0,
            },
            {
                "fieldname": "device_id",
                "label": "Device ID",
                "fieldtype": "Data",
                "insert_after": "paytm_tid",
                "is_system_generated": 0,
            },
        ]
    }

    create_custom_fields(custom_fields, update=True)