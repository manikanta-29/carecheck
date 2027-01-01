"""Read-only FHIR R4-style Appointment fixture for contract testing."""
import hmac
import os


def error(status, code):
    return status, {"resourceType":"OperationOutcome",
                    "issue":[{"severity":"error", "code":code}]}


def appointment(path, authorization):
    token = os.getenv("CARECHECK_TOKEN")
    if not token:
        return error(503, "transient")
    if not hmac.compare_digest((authorization or "").encode(), ("Bearer " + token).encode()):
        return error(401, "login")
    if path != "/fhir/Appointment/A1":
        return error(404, "not-found")
    return 200, {"resourceType":"Appointment", "id":"A1", "status":"booked",
                 "start":"2027-06-01T09:00:00Z", "end":"2027-06-01T09:30:00Z",
                 "participant":[{"actor":{"reference":"Patient/synthetic-1"},
                                 "status":"accepted"}]}
