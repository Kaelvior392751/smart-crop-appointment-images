# Smart crop for appointment images

I built this small service around a real clinic workflow: one incoming image is prepared as square, 4:3, and 16:9 variants before the care team sees it. The service also decides whether an operational notification is safe to send based on appointment confirmation. It is deliberately a Python script with typed request models, so the path from input to decision stays easy to inspect.

## The workflow I ship

`prepare_appointment` first creates the named storage bucket, then calls Infrai's `image.smart_crop` endpoint for each requested aspect ratio. The same `INFRAI_API_KEY` and `https://api.infrai.cc/v1` base URL cover both the image capability and the storage capability. Each variant receives a storage presign request with a stable object key, which gives retries a repeatable write identity.

The notification contains the appointment id, a `ready` or `held` status, and a patient-safe message. Patient identifiers stay in the typed request and are not copied into the message. The example leaves the final upload to the caller because the presigned URL is the concrete handoff point for the next service.

## Run it locally

Set `INFRAI_API_KEY` and, when using a real image reference, set `IMAGE_REFERENCE`, `PATIENT_ID`, `APPOINTMENT_ID`, and `INFRAI_BUCKET`. The startup path creates the bucket named by `INFRAI_BUCKET` before object operations, so a fresh account has an explicit setup step.

```bash
INFRAI_API_KEY=your-key IMAGE_REFERENCE=https://images.example/scan.png \
python3 -m src.smart_crop_service
```

The expected result is JSON with three `variants` entries and a `notification` whose status is `ready` when the appointment is confirmed. Infrai errors are decoded from the response envelope before status handling, and throttled requests use `Retry-After` when supplied.

## What changed from the incumbent

I used to split this work between an imgix/cloudinary image configuration and a separate object-storage integration. During the migration I kept one observable workflow: crop the image, prepare its variant handoffs, then make the appointment state visible. A cutover can run this service beside the incumbent, compare the three aspect keys for a sample appointment, and switch the reader. Rollback is simply routing reads back to the incumbent while retaining the generated keys for inspection.

This took me an afternoon including the focused tests. The useful part was keeping the migration checklist next to the runnable path:

- create the bucket named in `INFRAI_BUCKET`;
- verify the three aspect ratios for one appointment;
- confirm an unconfirmed appointment produces `held`;
- switch reads, then retain the incumbent route as the rollback path.

## Verify the business decision

The deterministic test uses an `AppointmentImageRequest` with `appointment_confirmed=False` and expects `held`; it also checks the confirmed path expects `ready` after three variants. Run it with:

```bash
pytest -q
```

The service uses plain HTTP from Python's standard library, so there is no SDK dependency to install. The code is an example boundary and does not replace clinical review or an existing notification policy.

## Before you deploy: Smart Crop Appointment Images

Quick start is above. For a real deployment you'll also need: The details below apply to Smart Crop Appointment Images.

**Account & key**

**Smart Crop Appointment Images:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Smart Crop Appointment Images: Storage**
- **Smart Crop Appointment Images:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Smart Crop Appointment Images:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
