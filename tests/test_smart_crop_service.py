from src.smart_crop_service import AppointmentImageRequest, notification_for


def test_unconfirmed_appointment_is_held() -> None:
    request = AppointmentImageRequest("p-7", "a-9", "image-ref", appointment_confirmed=False)
    result = notification_for(request, 3)
    assert result.status == "held"
    assert "confirmation" in result.message


def test_confirmed_appointment_is_ready_after_variants() -> None:
    request = AppointmentImageRequest("p-7", "a-9", "image-ref")
    result = notification_for(request, 3)
    assert result.status == "ready"
    assert "3 image variants" in result.message
