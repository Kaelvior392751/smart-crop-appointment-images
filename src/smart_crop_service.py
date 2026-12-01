"""Appointment image preparation with a small Infrai HTTP client."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

base_url = "https://api.infrai.cc/v1"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.status = status
        self.detail = detail


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
    def _request(self, method: str, path: str, body: Mapping[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for attempt in range(3):
            request = urllib.request.Request(self.base_url + path, data=payload, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read().decode("utf-8")
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read().decode("utf-8")
                if status == 429 and attempt < 2:
                    retry_after = error.headers.get("Retry-After")
                    time.sleep(float(retry_after) if retry_after else 2**attempt)
                    continue
                raise InfraiError("HTTP_ERROR", raw, status) from error
            except urllib.error.URLError as error:
                if attempt == 2:
                    raise RuntimeError(f"transport error: {error.reason}") from error
                time.sleep(2**attempt)
                continue
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            return envelope
        raise RuntimeError("request did not complete")

    def ensure_bucket(self, bucket: str) -> dict[str, Any]:
        return self._request("POST", "/v1/storage/bucket/create", {"name": bucket})

    def smart_crop(self, image: str, aspect: str) -> dict[str, Any]:
        return self._request("POST", "/v1/image/smart_crop", {"image": image, "aspect": aspect})

    def presign_variant(self, bucket: str, key: str) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/storage/object/presign/{bucket}/{key}",
            {"op": "put", "expires_seconds": 900, "content_type": "application/json", "idempotency_key": key},
        )


@dataclass(frozen=True)
class AppointmentImageRequest:
    patient_id: str
    appointment_id: str
    image: str
    aspects: tuple[str, ...] = ("1:1", "4:3", "16:9")
    appointment_confirmed: bool = True


@dataclass(frozen=True)
class PatientSafeNotification:
    appointment_id: str
    status: str
    message: str


def notification_for(request: AppointmentImageRequest, variant_count: int) -> PatientSafeNotification:
    if not request.appointment_confirmed:
        return PatientSafeNotification(request.appointment_id, "held", "Appointment needs confirmation before image delivery.")
    return PatientSafeNotification(
        request.appointment_id,
        "ready",
        f"Prepared {variant_count} image variants for the care team.",
    )


def prepare_appointment(request: AppointmentImageRequest, client: InfraiClient, bucket: str) -> dict[str, Any]:
    client.ensure_bucket(bucket)
    variants: list[dict[str, Any]] = []
    for aspect in request.aspects:
        crop = client.smart_crop(request.image, aspect)
        key = f"appointments/{request.appointment_id}/{aspect.replace(':', '-')}.json"
        signed = client.presign_variant(bucket, key)
        variants.append({"aspect": aspect, "crop": crop.get("data"), "upload": signed.get("data")})
    notification = notification_for(request, len(variants))
    return {"appointment_id": request.appointment_id, "variants": variants, "notification": notification.__dict__}


def main() -> None:
    api_key = os.environ["INFRAI_API_KEY"]
    request = AppointmentImageRequest(
        patient_id=os.environ.get("PATIENT_ID", "demo-patient"),
        appointment_id=os.environ.get("APPOINTMENT_ID", "demo-appointment"),
        image=os.environ.get("IMAGE_REFERENCE", "https://example.invalid/scan.png"),
    )
    result = prepare_appointment(request, InfraiClient(api_key), os.environ.get("INFRAI_BUCKET", "clinic-images"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
