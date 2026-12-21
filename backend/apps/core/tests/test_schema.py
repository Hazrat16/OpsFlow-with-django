"""OpenAPI schema (Step 3.5). The frontend's TypeScript types are generated
from it, so a broken or vague schema is a broken contract."""

import pytest
from django.core.management import call_command

SERVICES = "/api/v1/orgs/{org_slug}/services/"
SERVICE = "/api/v1/orgs/{org_slug}/services/{id}/"


@pytest.fixture(scope="module")
def schema():
    from drf_spectacular.generators import SchemaGenerator

    return SchemaGenerator().get_schema(request=None, public=True)


def test_schema_is_valid_and_has_no_warnings(tmp_path):
    # Same as CI would run. --fail-on-warn turns "couldn't infer the type
    # of X" into a failure, so vague types never reach the frontend.
    call_command(
        "spectacular",
        "--validate",
        "--fail-on-warn",
        "--file",
        str(tmp_path / "schema.yml"),
    )


def test_services_endpoints_and_methods(schema):
    assert set(schema["paths"][SERVICES]) == {"get", "post"}
    assert set(schema["paths"][SERVICE]) == {"get", "patch", "delete"}  # no PUT


def test_path_parameters_are_typed(schema):
    params = {
        p["name"]: p["schema"] for p in schema["paths"][SERVICE]["get"]["parameters"]
    }
    assert params["id"] == {"type": "string", "format": "uuid"}
    assert params["org_slug"]["type"] == "string"


def test_list_documents_pagination_and_filters(schema):
    get = schema["paths"][SERVICES]["get"]
    assert {p["name"] for p in get["parameters"]} >= {
        "cursor",
        "page_size",
        "is_active",
        "search",
        "ordering",
    }
    is_active = next(p for p in get["parameters"] if p["name"] == "is_active")
    assert is_active["schema"] == {"type": "boolean"}
    ok = get["responses"]["200"]["content"]["application/json"]["schema"]
    assert ok["$ref"].endswith("/PaginatedServiceList")


def test_request_and_response_components_are_split(schema):
    components = schema["components"]["schemas"]
    # Response: id and timestamps are always present.
    assert {"id", "created_at"} <= set(components["Service"]["required"])
    # Request: no read-only fields, and slug is optional (derived from name).
    request = components["ServiceRequest"]
    assert "id" not in request["properties"]
    assert request["required"] == ["name"]


def test_error_envelope_is_documented(schema):
    delete = schema["paths"][SERVICE]["delete"]["responses"]
    assert set(delete) >= {"204", "403", "404", "409"}
    ref = delete["409"]["content"]["application/json"]["schema"]["$ref"]
    assert ref.endswith("/ErrorResponse")


@pytest.mark.django_db
def test_schema_and_docs_are_served_without_login(api_client):
    response = api_client.get("/api/schema/?format=json")
    assert response.status_code == 200
    assert SERVICES in response.json()["paths"]
    assert api_client.get("/api/docs/").status_code == 200


def test_jwt_is_documented(schema):
    scheme = schema["components"]["securitySchemes"]["jwtAuth"]
    assert (scheme["type"], scheme["scheme"]) == ("http", "bearer")
    # Org endpoints require it; login and register don't.
    assert {"jwtAuth": []} in schema["paths"][SERVICES]["get"]["security"]
    login = schema["paths"]["/api/v1/auth/token/"]["post"]
    assert {"jwtAuth": []} not in login.get("security", [])


def test_role_enums_have_stable_names(schema):
    components = schema["components"]["schemas"]
    assert components["MembershipRoleEnum"]["enum"] == [
        "owner",
        "admin",
        "responder",
        "viewer",
    ]
    assert "owner" not in components["InvitationRoleEnum"]["enum"]


def test_incident_enums_have_stable_names(schema):
    # The frontend's generated types import these names; "StatusEnum" or
    # "KindEnum" would be renamed the day another model gets a status.
    components = schema["components"]["schemas"]
    assert components["IncidentStatusEnum"]["enum"] == [
        "triggered",
        "acknowledged",
        "resolved",
    ]
    assert components["IncidentSeverityEnum"]["enum"] == [
        "sev1",
        "sev2",
        "sev3",
        "sev4",
    ]
    assert "commented" in components["IncidentEventKindEnum"]["enum"]
    assert not {"StatusEnum", "SeverityEnum", "KindEnum"} & set(components)


def test_incident_actions_are_documented(schema):
    base = "/api/v1/orgs/{org_slug}/incidents/{number}/"
    ack = schema["paths"][base + "acknowledge/"]["post"]
    assert ack["responses"]["409"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }
    assert "requestBody" not in ack  # no body to send
    assert set(schema["paths"][base]) == {"get", "patch"}  # no put, no delete
