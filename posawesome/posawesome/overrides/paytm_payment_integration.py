import random
import re
import string
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import frappe
import requests
from frappe.utils import cint, flt

from posawesome.posawesome.api.utils import check_pos_profile_access
from posawesome.posawesome.overrides.paytm_checksum import generate_checksum

PAYTM_MODE_OF_PAYMENT = "Paytm Machine"
PAYTM_TIMEZONE = ZoneInfo("Asia/Kolkata")
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2
RETRYABLE_HTTP_CODES = (429, 500, 502, 503, 504)

POLL_INTERVAL_SECONDS = 3
# Status enquiries are cheap early on (the customer usually pays in seconds) and
# backed off later, so a 5-minute wait does not mean 100 status checks.
POLL_BACKOFF_AFTER_SECONDS = 30
POLL_INTERVAL_LATER_SECONDS = 10

# How long the POS is willing to wait for the terminal to push a result.
# Paytm's `timeoutConfig` only accepts 1-60 seconds, so larger waits must rely on
# the terminal's own push timeout (5 minutes by default).
PAYMENT_WAIT_DEFAULT = 300
PAYMENT_WAIT_MIN = 30
PAYMENT_WAIT_MAX = 900
# Extra wait after the terminal timeout, so a late confirmation is not missed.
TERMINAL_TIMEOUT_GRACE = 15

# Range accepted by Paytm's `timeoutConfig` body field.
TIMEOUT_CONFIG_MIN = 1
TIMEOUT_CONFIG_MAX = 60

_ID_SANITIZE_RE = re.compile(r"[^A-Za-z0-9]")

# Paytm requires 8-32 alphanumeric characters, unique per transaction.
MERCHANT_TXN_ID_MIN = 8
MERCHANT_TXN_ID_MAX = 32


def get_paytm_settings():
	return frappe.get_single("Paytm Settings")


def _paytm_timestamp():
	"""Current time in the timezone Paytm's clock runs on."""
	return datetime.now(PAYTM_TIMEZONE).strftime(TIMESTAMP_FORMAT)


def get_paytm_machine(pos_profile):
	"""Paytm machine credentials configured on the POS Profile.

	Every till points at its own EDC machine, so requests are routed through
	the machine (and merchant key) that belong to the POS Profile that raised
	them.
	"""
	if not pos_profile:
		frappe.throw("POS Profile is required to identify the Paytm machine")

	check_pos_profile_access(pos_profile)

	machine = frappe.db.get_value(
		"POS Profile",
		pos_profile,
		["paytm_mid", "paytm_tid", "merchant_key", "device_id"],
		as_dict=True,
	)

	if not machine or not (machine.paytm_mid and machine.paytm_tid):
		frappe.throw(f"POS Profile {pos_profile} has no Paytm MID/TID configured")

	if not machine.merchant_key:
		frappe.throw(f"POS Profile {pos_profile} has no Paytm merchant key configured")

	return machine


def generate_merchant_transaction_id(sales_invoice=None):
	"""Alphanumeric, 8-32 characters, unique per transaction (Paytm requirement).

	A suffix keeps two payment attempts on the same invoice from colliding,
	which Paytm rejects with "Duplicate Order Id".
	"""
	if not sales_invoice:
		frappe.throw("Sales Invoice is required to generate a merchant transaction ID")

	base = _ID_SANITIZE_RE.sub("", sales_invoice)[: MERCHANT_TXN_ID_MAX - 6]
	suffix = "".join(random.choices(string.digits, k=6))
	merchant_transaction_id = f"{base}{suffix}"

	if len(merchant_transaction_id) < MERCHANT_TXN_ID_MIN:
		merchant_transaction_id = merchant_transaction_id.ljust(MERCHANT_TXN_ID_MIN, "0")

	return merchant_transaction_id


def _post_with_retry(url, payload, error_title):
	last_exception = None

	for attempt in range(1, MAX_RETRIES + 1):
		try:
			response = requests.post(
				url,
				json=payload,
				headers={"Content-Type": "application/json"},
				timeout=30,
			)

		except requests.RequestException as e:
			last_exception = e
			frappe.log_error(
				title=f"{error_title} (attempt {attempt}/{MAX_RETRIES})",
				message=str(e),
			)
			if attempt < MAX_RETRIES:
				time.sleep(RETRY_BACKOFF_SECONDS * attempt)
			continue

		if response.status_code != 200:
			frappe.log_error(
				title=f"{error_title} - HTTP {response.status_code} (attempt {attempt}/{MAX_RETRIES})",
				message=response.text,
			)
			if response.status_code in RETRYABLE_HTTP_CODES and attempt < MAX_RETRIES:
				time.sleep(RETRY_BACKOFF_SECONDS * attempt)
				continue
			return response, None

		return response, None

	return None, {
		"status": "API_ERROR",
		"message": str(last_exception) if last_exception else "Unknown error contacting Paytm",
	}


def get_sales_invoice_by_transaction_id(merchant_transaction_id):
	return frappe.db.get_value(
		"Sales Invoice",
		{"custom_paytm_merchant_transaction_id": merchant_transaction_id},
		"name",
	)


def _to_paise(amount):
	"""Paytm expects the transaction amount as an integer number of paise."""
	return str(int(round(flt(amount) * 100)))


def _payment_wait_timeout(settings):
	"""How long the POS waits for the terminal before giving up (seconds)."""
	seconds = cint(settings.get("payment_timeout_seconds")) or PAYMENT_WAIT_DEFAULT
	return max(PAYMENT_WAIT_MIN, min(PAYMENT_WAIT_MAX, seconds))


def _timeout_config(wait_seconds):
	"""The `timeoutConfig` to send, or None when the terminal cannot be told.

	Paytm only accepts 1-60 here. A longer wait has to use the terminal's own
	push timeout instead of shortening it to 60.
	"""
	if TIMEOUT_CONFIG_MIN <= wait_seconds <= TIMEOUT_CONFIG_MAX:
		return wait_seconds
	return None


def _poll_interval(elapsed_seconds):
	return POLL_INTERVAL_SECONDS if elapsed_seconds < POLL_BACKOFF_AFTER_SECONDS else POLL_INTERVAL_LATER_SECONDS


def _pending_key(tid):
	return f"paytm:pending_request:{tid}"


def get_pending_request(tid):
	"""The request currently open on a terminal, if any.

	Paytm allows only one open payment request per terminal ("0333 Multiple
	payment request not allowed for same terminal"), so requests are gated on
	this before they are sent.
	"""
	return frappe.cache.get_value(_pending_key(tid))


def set_pending_request(tid, merchant_transaction_id, transaction_datetime, timeout_seconds):
	frappe.cache.set_value(
		_pending_key(tid),
		{
			"merchant_transaction_id": merchant_transaction_id,
			"transaction_datetime": transaction_datetime,
			"timeout_seconds": timeout_seconds,
		},
		expires_in_sec=timeout_seconds + TERMINAL_TIMEOUT_GRACE,
	)


def clear_pending_request(tid, merchant_transaction_id=None):
	current = frappe.cache.get_value(_pending_key(tid)) or {}
	if merchant_transaction_id and current.get("merchant_transaction_id") != merchant_transaction_id:
		return
	frappe.cache.delete_value(_pending_key(tid))


def _send_sale_request(settings, machine, merchant_transaction_id, amount, date, timeout_config=None):
	body = {
		"paytmMid": machine.paytm_mid,
		"paytmTid": machine.paytm_tid,
		"transactionDateTime": date,
		"merchantTransactionId": merchant_transaction_id,
		"merchantReferenceNo": merchant_transaction_id,
		"transactionAmount": _to_paise(amount),
	}
	if timeout_config:
		body["timeoutConfig"] = str(cint(timeout_config))

	checksum = generate_checksum(body, machine.merchant_key)
	payload = {
		"head": {
			"requestTimeStamp": date,
			"channelId": settings.channel_id,
			"checksum": checksum,
			"version": settings.version,
		},
		"body": body,
	}

	response, error = _post_with_retry(
		settings.sale_request_api_url, payload, "Paytm Sale API Error"
	)
	if error:
		frappe.log_error(
					title="Sale API failn",
					message=f"merchant_transaction_id={merchant_transaction_id}",
				)
		return {"payment_status": False, **error}
	if response.status_code != 200:
		return {
			"payment_status": False,
			"status": "SALE_API_FAILED",
			"http_code": response.status_code,
			"message": response.text,
		}

	try:
		response_json = response.json()
	except ValueError:
		return {
			"payment_status": False,
			"status": "INVALID_RESPONSE",
			"message": "Paytm returned an invalid JSON response",
			"response": response.text,
		}

	result_info = response_json.get("body", {}).get("resultInfo") or {}
	result_status = result_info.get("resultStatus")
	result_code_id = result_info.get("resultCodeId")

	# `timeoutConfig` is not enabled for every merchant configuration; fall back
	# to the terminal's own timeout rather than failing the payment.
	if result_code_id == "0002" and "timeoutConfig" in body:
		frappe.log_error(
			title="Paytm - timeoutConfig rejected, retrying without it",
			message=response.text,
		)
		return _send_sale_request(settings, machine, merchant_transaction_id, amount, date)

	# The terminal is still holding an earlier request. Not a payment failure:
	# the earlier request has to resolve (or expire) first.
	if result_code_id == "0333":
		return {
			"payment_status": False,
			"status": "TERMINAL_BUSY",
			"resultCode": result_info.get("resultCode"),
			"resultCodeId": result_code_id,
			"message": result_info.get("resultMsg") or "The Paytm machine is busy with another request",
			"response": response_json,
		}

	if result_status and result_status not in ("PENDING", "U"):
		if result_status not in ("SUCCESS","ACCEPTED_SUCCESS"):
			return {
				"payment_status": False,
				"status": "SALE_REQUEST_REJECTED",
				"resultCode": result_info.get("resultCode"),
				"resultCodeId": result_code_id,
				"message": result_info.get("resultMsg") or "Paytm rejected the sale request",
				"response": response_json,
			}

	return {
		"payment_status": True,
		"status": "REQUEST_SENT",
		"response": response_json,
	}


@frappe.whitelist()
def initiate_paytm_payment(amount, sales_invoice=None, pos_profile=None):
	settings = get_paytm_settings()

	if not sales_invoice:
		frappe.throw("Sales invoice is required")

	machine = get_paytm_machine(pos_profile)
	wait_seconds = _payment_wait_timeout(settings)

	# One open request per terminal: a second one is refused by Paytm with 0333.
	pending = get_pending_request(machine.paytm_tid)
	if pending:
		pending_id = pending.get("merchant_transaction_id")
		pending_invoice = get_sales_invoice_by_transaction_id(pending_id) if pending_id else None
		return {
			"payment_status": False,
			"status": "ALREADY_PENDING",
			"message": "A Paytm request is already open on this machine",
			"merchant_transaction_id": pending_id,
			"transaction_datetime": pending.get("transaction_datetime"),
			"timeout_seconds": pending.get("timeout_seconds") or wait_seconds,
			"paytm_tid": machine.paytm_tid,
			# Lets the POS follow the open request only when it is this invoice's.
			"invoice": pending_invoice,
			"same_invoice": pending_invoice == sales_invoice,
		}

	merchant_transaction_id = generate_merchant_transaction_id(sales_invoice)
	transaction_datetime = _paytm_timestamp()

	_save_transaction_reference(sales_invoice, merchant_transaction_id)
	result = _send_sale_request(
		settings,
		machine,
		merchant_transaction_id,
		amount,
		transaction_datetime,
		timeout_config=_timeout_config(wait_seconds),
	)
	result.update(
		{
			"merchant_transaction_id": merchant_transaction_id,
			"transaction_datetime": transaction_datetime,
			"timeout_seconds": wait_seconds,
			"paytm_tid": machine.paytm_tid,
		}
	)

	if result.get("payment_status"):
		set_pending_request(
			machine.paytm_tid, merchant_transaction_id, transaction_datetime, wait_seconds
		)
		frappe.enqueue(
			method="posawesome.posawesome.overrides.paytm_payment_integration.poll_paytm_payment_status",
			queue="long",
			timeout=wait_seconds + TERMINAL_TIMEOUT_GRACE + 30,
			enqueue_after_commit=True,
			merchant_transaction_id=merchant_transaction_id,
			transaction_datetime=transaction_datetime,
			amount=amount,
			pos_profile=pos_profile,
			timeout_seconds=wait_seconds,
		)
	else:
		_finalize_paytm_payment_on_invoice(merchant_transaction_id, 0, result)

	return result


def _save_transaction_reference(sales_invoice, merchant_transaction_id):
	try:
		doc = frappe.get_doc("Sales Invoice", sales_invoice)
		doc.custom_paytm_merchant_transaction_id = merchant_transaction_id
		doc.save()
	except Exception:
		frappe.log_error(
			title="Paytm - save transaction reference",
			message=frappe.get_traceback(),
		)


def _check_paytm_payment_status(settings, machine, merchant_transaction_id, transaction_datetime):
	status_body = {
		"paytmMid": machine.paytm_mid,
		"paytmTid": machine.paytm_tid,
		"transactionDateTime": transaction_datetime,
		"merchantTransactionId": merchant_transaction_id,
	}
	checksum = generate_checksum(status_body, machine.merchant_key)

	status_payload = {
		"head": {
			"requestTimeStamp": _paytm_timestamp(),
			"channelId": settings.channel_id,
			"checksum": checksum,
			"version": settings.version,
		},
		"body": status_body,
	}

	response, error = _post_with_retry(
		settings.status_enquiry_api_url, status_payload, "Paytm Status API Error"
	)
	if error:
		frappe.log_error(
					title="Getting error while status check api call",
					message=f"merchant_transaction_id={merchant_transaction_id}",
				)
		return {"verified": False, **error}

	if response.status_code != 200:
		return {
			"verified": False,
			"status": "HTTP_ERROR",
			"http_code": response.status_code,
			"message": response.text,
		}

	try:
		status_response = response.json()
	except ValueError:
		return {
			"verified": False,
			"status": "INVALID_RESPONSE",
			"message": "Paytm returned an invalid JSON response",
			"response": response.text,
		}

	result_info = status_response.get("body", {}).get("resultInfo", {})

	result_status = result_info.get("resultStatus")
	result_code = result_info.get("resultCode")
	result_code_id = result_info.get("resultCodeId")
	result_message = result_info.get("resultMsg")

	if result_status == "SUCCESS" and result_code == "S" and result_code_id == "0000":
		return {
			"verified": True,
			"status": "VERIFIED",
			"resultCode": result_code,
			"resultCodeId": result_code_id,
			"message": result_message,
			"response": status_response,
		}

	elif result_status in ("PENDING", "U"):
		return {
			"verified": False,
			"status": "PENDING",
			"resultCode": result_code,
			"resultCodeId": result_code_id,
			"message": result_message,
			"response": status_response,
		}

	else:
		return {
			"verified": False,
			"status": "FAILED",
			"resultCode": result_code,
			"resultCodeId": result_code_id,
			"message": result_message,
			"response": status_response,
		}


def poll_paytm_payment_status(
	merchant_transaction_id, transaction_datetime, amount=0, pos_profile=None, timeout_seconds=None
):
	settings = get_paytm_settings()
	timeout_seconds = timeout_seconds or _payment_wait_timeout(settings)
	started_at = time.monotonic()
	deadline = started_at + timeout_seconds + TERMINAL_TIMEOUT_GRACE
	result = None
	machine = None

	try:
		machine = get_paytm_machine(pos_profile)
	except Exception:
		frappe.log_error(
			title="Paytm - poll could not resolve the POS Profile machine",
			message=f"merchant_transaction_id={merchant_transaction_id}, pos_profile={pos_profile}",
		)
		result = {
			"verified": False,
			"status": "API_ERROR",
			"message": "Could not resolve the Paytm machine for the POS Profile",
		}

	if result is None:
		while time.monotonic() < deadline:
			result = _check_paytm_payment_status(
				settings, machine, merchant_transaction_id, transaction_datetime
			)

			if result.get("status") != "PENDING":
				break

			interval = _poll_interval(time.monotonic() - started_at)
			time.sleep(min(interval, max(deadline - time.monotonic(), 0)))

	if result is None:
		result = {
			"verified": False,
			"status": "API_ERROR",
			"message": "No response received from Paytm status enquiry",
		}
	elif result.get("status") == "PENDING":
		result = dict(result, status="TIMEOUT", message="Gave up waiting for Paytm to resolve the transaction")

	if machine:
		clear_pending_request(machine.paytm_tid, merchant_transaction_id)

	_finalize_paytm_payment_on_invoice(merchant_transaction_id, amount, result)
	return result


def _finalize_paytm_payment_on_invoice(merchant_transaction_id, amount, result):
	sales_invoice = get_sales_invoice_by_transaction_id(merchant_transaction_id)

	if not sales_invoice:
		frappe.log_error(
			title="Paytm - no invoice found for transaction",
			message=f"merchant_transaction_id={merchant_transaction_id}",
		)
		return

	try:
		doc = frappe.get_doc("Sales Invoice", sales_invoice)
		doc.custom_paytm_payment_response = result

		if result.get("verified") and flt(amount):
			already_recorded = any(
				p.mode_of_payment == PAYTM_MODE_OF_PAYMENT and flt(p.amount) == flt(amount)
				for p in doc.payments
			)
			if not already_recorded:
				doc.append(
					"payments",
					{
						"mode_of_payment": PAYTM_MODE_OF_PAYMENT,
						"amount": flt(amount),
						"base_amount": flt(amount),
					},
				)

		doc.save()
		frappe.db.commit()
	except Exception:
		frappe.log_error(
			title="Paytm - record payment on invoice",
			message=frappe.get_traceback(),
		)


@frappe.whitelist()
def get_paytm_payment_status(sales_invoice=None, merchant_transaction_id=None):
	# The transaction id is authoritative: an invoice can have an older response
	# stored from a previous attempt.
	if merchant_transaction_id:
		sales_invoice = get_sales_invoice_by_transaction_id(merchant_transaction_id) or sales_invoice

	if not sales_invoice:
		frappe.throw("Provide either sales_invoice or merchant_transaction_id")

	response = frappe.db.get_value(
		"Sales Invoice",
		sales_invoice,
		["custom_paytm_payment_response"],
	)

	return {
		"sales_invoice": sales_invoice,
		"response": response,
	}
