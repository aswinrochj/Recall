from fastapi.testclient import TestClient

from tests.conftest import login

EC3401 = {
    "code": "ec3401",
    "name": "Networks and Security",
    "regulation": 2021,
    "semester": 4,
    "units": [{"number": n, "name": f"Unit {n}"} for n in range(1, 6)],
}


def test_admin_creates_subject_and_students_can_read(client: TestClient) -> None:
    login(client, "admin@college.edu")
    res = client.post("/subjects", json=EC3401)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["code"] == "EC3401"  # normalised to upper case
    assert [u["number"] for u in body["units"]] == [1, 2, 3, 4, 5]

    login(client, "student@college.edu")
    listed = client.get("/subjects").json()
    assert [s["code"] for s in listed] == ["EC3401"]
    assert listed[0]["papers_done"] == 0


def test_student_cannot_create_subject(client: TestClient) -> None:
    login(client, "student@college.edu")
    assert client.post("/subjects", json=EC3401).status_code == 403


def test_duplicate_subject_is_409(client: TestClient) -> None:
    login(client, "admin@college.edu")
    assert client.post("/subjects", json=EC3401).status_code == 201
    assert client.post("/subjects", json=EC3401).status_code == 409


def test_duplicate_unit_numbers_rejected(client: TestClient) -> None:
    login(client, "admin@college.edu")
    bad = {**EC3401, "units": [{"number": 1, "name": "a"}, {"number": 1, "name": "b"}]}
    assert client.post("/subjects", json=bad).status_code == 422


def test_syllabus_editor_renames_keeps_ids_and_removes(client: TestClient) -> None:
    login(client, "admin@college.edu")
    subject = client.post("/subjects", json=EC3401).json()
    unit1_id = subject["units"][0]["id"]
    new_units = [{"number": 1, "name": "Network Models"}, {"number": 2, "name": "Network Layer"}]
    res = client.put(f"/subjects/{subject['id']}/units", json=new_units)
    assert res.status_code == 200
    units = res.json()["units"]
    assert [(u["number"], u["name"]) for u in units] == [
        (1, "Network Models"),
        (2, "Network Layer"),
    ]
    assert units[0]["id"] == unit1_id  # renamed in place, not re-created


def test_unknown_subject_404(client: TestClient) -> None:
    login(client, "student@college.edu")
    assert client.get("/subjects/999999").status_code == 404
