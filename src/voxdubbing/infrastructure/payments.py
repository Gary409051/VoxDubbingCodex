from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from voxdubbing.infrastructure.settings import Settings


@dataclass(frozen=True)
class CheckoutSessionResult:
    provider: str
    provider_reference: str
    checkout_url: str
    metadata: dict


@dataclass(frozen=True)
class PaymentWebhookEvent:
    provider: str
    provider_reference: str | None
    event_type: str
    payload: dict
    job_id: str | None = None
    account_key: str | None = None


class PaymentProvider:
    provider_name: str

    def create_checkout_session(
        self,
        *,
        job_id: str,
        amount_due: float,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict,
        line_item_name: str = "VoxDubbing unlock",
        line_item_description: str | None = None,
    ) -> CheckoutSessionResult:
        raise NotImplementedError

    def parse_webhook_event(self, payload: dict) -> PaymentWebhookEvent | None:
        raise NotImplementedError

    def parse_webhook_request(
        self,
        *,
        raw_body: bytes,
        headers: Mapping[str, str] | None = None,
    ) -> PaymentWebhookEvent | None:
        del headers
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid payment webhook payload.") from exc
        return self.parse_webhook_event(payload)


class MockStripeCheckoutProvider(PaymentProvider):
    provider_name = "stripe_checkout"

    def __init__(self, settings: Settings):
        self._settings = settings

    def create_checkout_session(
        self,
        *,
        job_id: str,
        amount_due: float,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict,
        line_item_name: str = "VoxDubbing unlock",
        line_item_description: str | None = None,
    ) -> CheckoutSessionResult:
        del line_item_name, line_item_description
        session_id = f"cs_mock_{uuid4().hex[:24]}"
        checkout_url = f"{self._settings.app_base_url.rstrip('/')}/mock-checkout/{session_id}"
        return CheckoutSessionResult(
            provider=self.provider_name,
            provider_reference=session_id,
            checkout_url=checkout_url,
            metadata={
                "success_url": success_url,
                "cancel_url": cancel_url,
                "currency": currency.lower(),
                "amount_due": amount_due,
                "job_id": job_id,
                **metadata,
            },
        )

    def parse_webhook_event(self, payload: dict) -> PaymentWebhookEvent | None:
        event_type = str(payload.get("type") or "").strip()
        provider_reference = str((((payload.get("data") or {}).get("object") or {}).get("id")) or "").strip()
        if not event_type or not provider_reference:
            return None
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_reference=provider_reference,
            event_type=event_type,
            payload=payload,
        )


class StripeCheckoutProvider(PaymentProvider):
    provider_name = "stripe_checkout"

    def __init__(self, settings: Settings):
        self._settings = settings

    def create_checkout_session(
        self,
        *,
        job_id: str,
        amount_due: float,
        currency: str,
        success_url: str,
        cancel_url: str,
        metadata: dict,
        line_item_name: str = "VoxDubbing unlock",
        line_item_description: str | None = None,
    ) -> CheckoutSessionResult:
        if not self._settings.stripe_api_key:
            raise ValueError("Stripe API key is not configured.")
        response = self._post_form(
            "/v1/checkout/sessions",
            {
                "mode": "payment",
                "success_url": success_url,
                "cancel_url": cancel_url,
                "client_reference_id": job_id,
                "line_items[0][quantity]": "1",
                "line_items[0][price_data][currency]": currency.lower(),
                "line_items[0][price_data][unit_amount]": str(_amount_to_minor_units(amount_due)),
                "line_items[0][price_data][product_data][name]": line_item_name,
                "line_items[0][price_data][product_data][description]": (
                    line_item_description or f"Localized dubbing unlock for job {job_id}"
                ),
                "payment_intent_data[metadata][job_id]": job_id,
                "payment_intent_data[metadata][provider]": self.provider_name,
                **_flatten_metadata("metadata", {"job_id": job_id, **metadata}),
            },
        )
        session_id = str(response.get("id") or "").strip()
        checkout_url = str(response.get("url") or "").strip()
        if not session_id or not checkout_url:
            raise RuntimeError("Stripe checkout session response was missing id or url.")
        return CheckoutSessionResult(
            provider=self.provider_name,
            provider_reference=session_id,
            checkout_url=checkout_url,
            metadata={
                "success_url": success_url,
                "cancel_url": cancel_url,
                "currency": currency.lower(),
                "amount_due": amount_due,
                "job_id": job_id,
                **metadata,
            },
        )

    def parse_webhook_event(self, payload: dict) -> PaymentWebhookEvent | None:
        event_type = str(payload.get("type") or "").strip()
        event_object = ((payload.get("data") or {}).get("object") or {})
        if not event_type or not isinstance(event_object, dict):
            return None
        metadata = event_object.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        provider_reference_raw = event_object.get("id")
        provider_reference = str(provider_reference_raw).strip() if provider_reference_raw else None
        job_id = str(event_object.get("client_reference_id") or metadata.get("job_id") or "").strip() or None
        account_key = str(metadata.get("account_key") or "").strip() or None
        if event_type.startswith("checkout.session.") and not provider_reference:
            return None
        if event_type == "payment_intent.payment_failed" and not provider_reference and not job_id and not account_key:
            return None
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_reference=provider_reference,
            event_type=event_type,
            payload=payload,
            job_id=job_id,
            account_key=account_key,
        )

    def parse_webhook_request(
        self,
        *,
        raw_body: bytes,
        headers: Mapping[str, str] | None = None,
    ) -> PaymentWebhookEvent | None:
        secret = self._settings.stripe_webhook_secret
        signature = _header_lookup(headers, "stripe-signature")
        if secret:
            if not signature:
                raise ValueError("Missing Stripe-Signature header.")
            _verify_stripe_signature(
                raw_body=raw_body,
                signature_header=signature,
                secret=secret,
                tolerance_seconds=self._settings.stripe_webhook_tolerance_seconds,
            )
        return super().parse_webhook_request(raw_body=raw_body, headers=headers)

    def _post_form(self, path: str, payload: dict[str, str]) -> dict:
        request = Request(
            url=f"{self._settings.stripe_api_base_url.rstrip('/')}{path}",
            data=urlencode(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._settings.stripe_api_key}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                body = response.read().decode("utf-8")
        except Exception as exc:
            raise RuntimeError("Stripe checkout session request failed.") from exc
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Stripe checkout session response was not valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("Stripe checkout session response had an unexpected shape.")
        if isinstance(parsed.get("error"), dict):
            message = str((parsed.get("error") or {}).get("message") or "").strip()
            raise RuntimeError(message or "Stripe checkout session request returned an error.")
        return parsed


def build_payment_provider(settings: Settings, provider_name: str | None = None) -> PaymentProvider:
    normalized = (provider_name or settings.payment_provider).strip().lower()
    if normalized in {"mock_stripe", "mock"}:
        return MockStripeCheckoutProvider(settings)
    if normalized in {"stripe", "stripe_checkout"}:
        return StripeCheckoutProvider(settings)
    return MockStripeCheckoutProvider(settings)


def _amount_to_minor_units(amount: float) -> int:
    return max(0, int(round(amount * 100)))


def _flatten_metadata(prefix: str, metadata: dict) -> dict[str, str]:
    flattened: dict[str, str] = {}
    for key, value in metadata.items():
        if value is None:
            continue
        flattened[f"{prefix}[{key}]"] = str(value)
    return flattened


def _header_lookup(headers: Mapping[str, str] | None, target_key: str) -> str | None:
    if headers is None:
        return None
    for key, value in headers.items():
        if key.lower() == target_key.lower():
            return value
    return None


def _verify_stripe_signature(
    *,
    raw_body: bytes,
    signature_header: str,
    secret: str,
    tolerance_seconds: int,
) -> None:
    timestamp: int | None = None
    signatures: list[str] = []
    for part in signature_header.split(","):
        key, _, value = part.partition("=")
        key = key.strip()
        value = value.strip()
        if key == "t" and value:
            try:
                timestamp = int(value)
            except ValueError as exc:
                raise ValueError("Invalid Stripe webhook signature timestamp.") from exc
        elif key == "v1" and value:
            signatures.append(value)
    if timestamp is None or not signatures:
        raise ValueError("Stripe webhook signature header was incomplete.")
    if tolerance_seconds > 0 and abs(int(time.time()) - timestamp) > tolerance_seconds:
        raise ValueError("Stripe webhook signature timestamp was outside the allowed tolerance.")
    signed_payload = f"{timestamp}.{raw_body.decode('utf-8')}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, signature) for signature in signatures):
        raise ValueError("Stripe webhook signature verification failed.")
