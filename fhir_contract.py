"""Validate a loopback HTTP exchange against typed FHIR R4B models."""
import json
import os
import secrets
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from fhir.resources.R4B.appointment import Appointment
from fhir.resources.R4B.operationoutcome import OperationOutcome
from api import Handler


def check():
    token = secrets.token_urlsafe(32)
    with patch.dict(os.environ, CARECHECK_TOKEN=token), ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for key, rid, status in [(None,"A1",401), ("wrong","A1",401),
                                     (token,"missing",404), (token,"A1",200)]:
                url = f"http://127.0.0.1:{server.server_port}/fhir/Appointment/{rid}"
                req = Request(url, headers={"Authorization":"Bearer "+key} if key else {})
                try:
                    response = urlopen(req, timeout=4)
                except HTTPError as exc:
                    response = exc
                with response:
                    assert response.code == status
                    assert response.headers.get_content_type() == "application/fhir+json"
                    assert response.headers["Cache-Control"] == "no-store"
                    data = json.load(response)
                if status == 200:
                    appt = Appointment(**data)
                    assert appt.id == rid and appt.end > appt.start
                    assert appt.participant[0].actor.reference == "Patient/synthetic-1"
                else:
                    outcome = OperationOutcome(**data)
                    assert outcome.issue[0].code == ("login" if status == 401 else "not-found")
                print(rid, status, data["resourceType"])
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    check()
