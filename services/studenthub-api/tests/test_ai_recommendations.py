from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.models.entities import Hostel, MessPlan, RoommateProfile
from app.services.seed import ensure_seed_data


@pytest.fixture()
def ai_client(tmp_path):
    db_file = tmp_path / "test_ai.db"
    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        ensure_seed_data(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"name": "Test Student", "email": "ai.student@test.edu", "password": "Password123!", "role": "student"},
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["session"]["token"]
        yield client, TestingSessionLocal, {"Authorization": f"Bearer {token}"}
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def test_smart_room_finder_and_alternatives(ai_client):
    client, _, headers = ai_client

    # Room search in Kanpur under 5000 with Wi-Fi
    res = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a room in Kanpur under 5000 with Wi-Fi", "conversationId": "rooms-1"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["intent"] == "room_search"
    assert len(data["rooms"]) >= 2
    for room in data["rooms"]:
        assert "kanpur" in room["city"].lower() or "kanpur" in room["location"].lower()
        assert room["monthlyRent"] <= 5000
        assert any("wi-fi" in a.lower() for a in room["amenities"])
        assert room["safetyScore"] > 0
        assert len(room["whyMatches"]) >= 1

    # Impossible budget returns empty exact rooms + closest real alternative explaining difference
    empty_res = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a room in Kanpur under 2000", "conversationId": "rooms-2"},
    )
    assert empty_res.status_code == 200
    empty_data = empty_res.json()
    assert empty_data["rooms"] == []
    assert len(empty_data["alternatives"]) >= 1
    assert "above your" in " ".join(empty_data["alternatives"][0]["differences"]).lower()
    assert "closest alternative" in empty_data["reply"].lower()


def test_smart_roommate_matching_hobbies_sleep_and_diet(ai_client):
    client, _, headers = ai_client

    # Hobby match: cricket, gaming, coding -> Kabir Verma ranks top with deterministic score
    res_gaming = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a roommate who enjoys cricket, gaming and coding", "conversationId": "rm-1"},
    )
    assert res_gaming.status_code == 200
    rm_gaming = res_gaming.json()["roommates"]
    assert len(rm_gaming) >= 1
    assert rm_gaming[0]["name"] == "Kabir Verma"
    assert set(h.lower() for h in rm_gaming[0]["sharedInterests"]) == {"cricket", "gaming", "coding"}

    # Re-running produces exact same deterministic score (no randomness)
    res_repeat = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a roommate who enjoys cricket, gaming and coding", "conversationId": "rm-1b"},
    )
    assert res_repeat.json()["roommates"][0]["compatibilityScore"] == rm_gaming[0]["compatibilityScore"]

    # Different sleep schedule & hobbies -> Early riser + reading & chess -> Aarav Singh
    res_early = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find an early riser roommate who likes reading and chess", "conversationId": "rm-2"},
    )
    assert res_early.status_code == 200
    rm_early = res_early.json()["roommates"]
    assert len(rm_early) >= 1
    assert rm_early[0]["name"] == "Aarav Singh"
    assert rm_early[0]["sleep"] == "Early riser"

    # Night owl + Non-Vegetarian -> Devansh Sharma / Rohan Mishra
    res_night = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a night owl non-vegetarian roommate who likes coding and gaming", "conversationId": "rm-3"},
    )
    assert res_night.status_code == 200
    rm_night = res_night.json()["roommates"]
    assert len(rm_night) >= 1
    assert rm_night[0]["name"] == "Devansh Sharma"


def test_smart_mess_finder_veg_and_non_veg(ai_client):
    client, _, headers = ai_client

    res_veg = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a vegetarian mess near campus under 3000", "conversationId": "mess-1"},
    )
    assert res_veg.status_code == 200
    veg_data = res_veg.json()
    assert veg_data["intent"] == "mess_search"
    assert len(veg_data["messOptions"]) >= 1
    for m in veg_data["messOptions"]:
        assert m["monthlyCost"] <= 3000
        assert "veg" in m["dietType"].lower()
        assert m["dietType"].lower() != "non-vegetarian"

    res_nonveg = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a non-vegetarian mess in Delhi", "conversationId": "mess-2"},
    )
    assert res_nonveg.status_code == 200
    nv_data = res_nonveg.json()
    assert len(nv_data["messOptions"]) >= 1
    assert any("non" in m["dietType"].lower() for m in nv_data["messOptions"])


def test_combinations_dynamic_across_budgets_locations_and_priorities(ai_client):
    client, _, _ = ai_client

    # 1. Budget 5000 -> no complete living package fits, returns explanation + alternatives
    r5 = client.get("/api/decision/combinations?max_monthly_cost=5000")
    assert r5.status_code == 200
    d5 = r5.json()
    assert d5["combinations"] == []
    assert len(d5["alternatives"]) >= 1
    assert "5,000" in d5["explanation"]

    # 2. Budget 10000 -> fits budget options (e.g., Kanpur / Lucknow), total <= 10000
    r10 = client.get("/api/decision/combinations?max_monthly_cost=10000")
    assert r10.status_code == 200
    d10 = r10.json()
    assert len(d10["combinations"]) >= 1
    for c in d10["combinations"]:
        mc = c["monthlyCost"]
        assert mc["total"] == pytest.approx(mc["room"] + mc["mess"] + mc["transport"] + mc["essentials"], abs=0.01)
        assert mc["total"] <= 10000
        assert c["remainingBudget"] >= 0

    # 3. Budget 15000 -> includes higher-tier options not present at 10000
    r15 = client.get("/api/decision/combinations?max_monthly_cost=15000")
    assert r15.status_code == 200
    d15 = r15.json()
    assert len(d15["combinations"]) > len(d10["combinations"])

    # 4. Different locations yield distinct local rooms & messes
    r_kanpur = client.get("/api/decision/combinations?max_monthly_cost=15000&location=Kanpur")
    r_noida = client.get("/api/decision/combinations?max_monthly_cost=15000&location=Noida")
    assert r_kanpur.status_code == 200 and r_noida.status_code == 200
    assert r_kanpur.json()["combinations"][0]["room"]["id"] != r_noida.json()["combinations"][0]["room"]["id"]
    assert "kanpur" in r_kanpur.json()["combinations"][0]["room"]["area"].lower()
    assert "noida" in r_noida.json()["combinations"][0]["room"]["area"].lower()

    # 5. Priority weight adjustments (affordability vs safety vs location)
    r_cheap = client.get("/api/decision/combinations?max_monthly_cost=15000&priority=affordability")
    r_safe = client.get("/api/decision/combinations?max_monthly_cost=15000&priority=safety")
    r_loc = client.get("/api/decision/combinations?max_monthly_cost=15000&priority=location")
    assert r_cheap.json()["weightsUsed"]["budget_suitability"] > 0.35
    assert r_safe.json()["weightsUsed"]["safety"] > 0.20
    assert r_loc.json()["weightsUsed"]["location"] > 0.30
    assert r_cheap.json()["combinations"][0]["monthlyCost"]["total"] <= r_safe.json()["combinations"][0]["monthlyCost"]["total"]


def test_conversational_followups_and_recalculation(ai_client):
    client, _, headers = ai_client
    cid = "conv-flow-1"

    # Turn 1: Room search in Kanpur under 8000
    t1 = client.post("/api/ai/chat", headers=headers, json={"message": "Find a room under ₹8,000 in Kanpur.", "conversationId": cid})
    assert t1.status_code == 200
    assert t1.json()["intent"] == "room_search"
    assert t1.json()["context"]["location"] == "Kanpur"
    assert len(t1.json()["rooms"]) >= 1

    # Turn 2: Follow-up mess nearby -> uses Kanpur context, ignores 8000 room cap
    t2 = client.post("/api/ai/chat", headers=headers, json={"message": "Find a mess nearby.", "conversationId": cid})
    assert t2.status_code == 200
    assert t2.json()["intent"] == "mess_search"
    assert t2.json()["context"]["location"] == "Kanpur"
    assert len(t2.json()["messOptions"]) >= 1
    assert all("kanpur" in m["location"].lower() for m in t2.json()["messOptions"])

    # Turn 3: Vegetarian only -> narrows Kanpur mess to Vegetarian
    t3 = client.post("/api/ai/chat", headers=headers, json={"message": "Vegetarian only.", "conversationId": cid})
    assert t3.status_code == 200
    assert t3.json()["intent"] == "mess_search"
    assert all(m["dietType"].lower() == "vegetarian" for m in t3.json()["messOptions"])

    # Turn 4: Best complete combination -> recalculates in Kanpur with Vegetarian diet
    t4 = client.post("/api/ai/chat", headers=headers, json={"message": "Now find the best complete combination.", "conversationId": cid})
    assert t4.status_code == 200
    assert t4.json()["intent"] == "combination"
    combo_kanpur = t4.json()["combinations"][0]
    assert "kanpur" in combo_kanpur["room"]["area"].lower()
    assert "veg" in combo_kanpur["mess"]["dietType"].lower()

    # Turn 5: Change budget to 15000 and location to Noida -> recalculates dynamically!
    t5 = client.post("/api/ai/chat", headers=headers, json={"message": "Change location to Noida under 15000", "conversationId": cid})
    assert t5.status_code == 200
    combo_noida = t5.json()["combinations"][0]
    assert combo_noida["room"]["id"] != combo_kanpur["room"]["id"]
    assert "noida" in combo_noida["room"]["area"].lower()


def test_missing_database_data_and_llm_fallback(ai_client):
    client, SessionLocal, headers = ai_client

    # Verify fallback works cleanly if LLM extraction fails/raises
    with patch("app.services.providers.OpenAIProvider.extract_requirements", new=AsyncMock(return_value=None)):
        res = client.post(
            "/api/ai/chat",
            headers=headers,
            json={"message": "I need the cheapest option in Kanpur under 10000", "conversationId": "fallback-1"},
        )
        assert res.status_code == 200
        assert res.json()["intent"] == "combination"
        assert len(res.json()["combinations"]) >= 1

    # Simulate missing database records (no mess plans, no roommate profiles, no hostels)
    with SessionLocal() as db:
        db.query(MessPlan).delete()
        db.query(RoommateProfile).delete()
        db.query(Hostel).delete()
        db.commit()

    empty_combo = client.get("/api/decision/combinations?max_monthly_cost=15000")
    assert empty_combo.status_code == 200
    assert empty_combo.json()["combinations"] == []
    assert "insufficient" in empty_combo.json()["explanation"].lower()

    empty_chat = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Find a room in Kanpur under 5000", "conversationId": "empty-db"},
    )
    assert empty_chat.status_code == 200
    assert empty_chat.json()["rooms"] == []
