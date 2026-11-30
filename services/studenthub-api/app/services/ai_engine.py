from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import load_config
from app.models.entities import AIChatSession, Hostel, RoommateProfile
from app.services.providers import OpenAIProvider
from app.services.recommendation_engine import (
    RoomSearchCriteria,
    calculate_combinations,
    search_mess,
    search_products,
    search_roommates,
    search_rooms,
    split_pipe_or_comma,
)

KNOWN_LOCATIONS = [
    "north campus",
    "university lake",
    "metro gate",
    "kamla nagar",
    "mukherjee nagar",
    "kalyanpur",
    "kakadeo",
    "rawatpur",
    "gomti nagar",
    "aliganj",
    "sector 62",
    "kanpur",
    "delhi",
    "lucknow",
    "noida",
    "varanasi",
    "gorakhpur",
    "mumbai",
    "aitd",
    "iit kanpur",
    "campus",
]

KNOWN_AMENITIES = {
    "wi-fi": ("wi-fi", "wifi", "internet", "broadband", "fiber"),
    "meals": ("meals", "food included", "with food", "tiffin"),
    "security": ("security", "cctv", "biometric", "safe", "safety", "warden", "guard"),
    "laundry": ("laundry", "washing"),
    "parking": ("parking", "bike", "cycle"),
    "study room": ("study room", "study lounge", "study desk", "library"),
    "gym": ("gym", "fitness"),
    "ac": ("ac", "air condition"),
    "ro water": ("ro water", "purifier"),
}

KNOWN_HOBBIES = [
    "cricket",
    "gaming",
    "coding",
    "programming",
    "reading",
    "chess",
    "music",
    "gym",
    "fitness",
    "football",
    "badminton",
    "sports",
    "painting",
]

COURSE_KEYWORDS = {
    "computer science": ("computer science", "cse", "cs "),
    "business analytics": ("business analytics", "mba", "bba", "business"),
    "mechanical": ("mechanical", "mech"),
    "electronics": ("electronics", "ece", "eee"),
    "information technology": ("information technology", " it "),
    "biotechnology": ("biotech", "biotechnology"),
}


def _extract_budget(text_lower: str) -> tuple[float | None, bool]:
    # Matches patterns like "under 5000", "below ₹8,000", "max 10k", "budget 12,000", "within rs 3000"
    patterns = [
        r"(?:under|below|less than|max|maximum|within|upto|up to|at most|strictly)\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k)?\b",
        r"(?:budget|price|rent|cost|around|of)\s*(?:is|of|:)?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k)?\b",
        r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(k)?\b",
        r"\b(\d{4,5})\b",
        r"\b(\d{1,2})\s*k\b",
    ]
    strict = any(w in text_lower for w in ("under", "below", "less than", "max", "maximum", "within", "upto", "up to", "at most", "strictly", "only"))
    for idx, pat in enumerate(patterns):
        match = re.search(pat, text_lower)
        if match:
            raw_num = match.group(1).replace(",", "")
            val = float(raw_num)
            has_k = len(match.groups()) >= 2 and match.group(2) == "k"
            if idx == 4 or has_k:
                val *= 1000
            if val >= 50:
                return val, strict or idx == 0
    return None, False


def _extract_distance(text_lower: str) -> float | None:
    m = re.search(r"(?:within|under|below|less than)\s*(\d+(?:\.\d+)?)\s*km", text_lower)
    if m:
        return float(m.group(1))
    if any(p in text_lower for p in ("walking distance", "walkable")):
        return 1.0
    if any(p in text_lower for p in ("close to college", "close to campus", "near campus", "near college")):
        return 1.5
    return None


def _extract_location(text: str, db: Session) -> str | None:
    lower = text.lower()
    # Check DB cities/areas dynamically first so newly added owner listings are always discoverable
    db_locations: set[str] = set()
    for h in db.query(Hostel).all():
        for val in (h.city, h.area, h.campus_landmark):
            if val and len(val.strip()) >= 3:
                db_locations.add(val.strip().lower())

    all_candidates = sorted(set(KNOWN_LOCATIONS) | db_locations, key=len, reverse=True)
    for loc in all_candidates:
        if loc == "campus":
            if any(p in lower for p in ("near campus", "on campus", "around campus", "campus")):
                return "Campus"
            continue
        if re.search(rf"\b{re.escape(loc)}\b", lower):
            return loc.title() if loc not in {"iit kanpur", "aitd"} else loc.upper()

    # Regex fallback for "in <City>" or "near <Area>"
    m = re.search(r"\b(?:in|at|near|around)\s+([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,})?)", text)
    if m:
        candidate = m.group(1).strip()
        if candidate.lower() not in {"budget", "room", "mess", "hostel", "pg", "campus", "college", "student"}:
            return candidate
    return None


def _has_word(text_lower: str, *words: str) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text_lower) is not None for w in words)


def parse_query_rule_based(message: str, context: dict[str, Any], db: Session) -> dict[str, Any]:
    lower = f" {message.strip().lower()} "

    # Priorities
    priorities: list[str] = []
    if any(w in lower for w in ("cheapest", "lowest", "affordable", "economical", "tight budget", "save money", "budget-friendly")):
        priorities.append("affordability")
    if _has_word(lower, "safety", "safe", "secure", "security", "cctv", "biometric", "warden"):
        priorities.append("safety")
    if any(w in lower for w in ("close to college", "near campus", "walking distance", "closest", "commute")) or _has_word(lower, "location"):
        priorities.append("location")
    if any(w in lower for w in ("similar hobbies", "compatible", "same interests", "good roommate", "like-minded")):
        priorities.append("compatibility")
    if any(w in lower for w in ("best amenities", "high rated", "luxury", "quality")):
        priorities.append("room_quality")
    if any(w in lower for w in ("good food", "best mess", "tasty", "healthy food")):
        priorities.append("food")

    budget, strict_budget = _extract_budget(lower)
    location = _extract_location(message, db)
    max_distance_km = _extract_distance(lower)

    room_type = None
    if _has_word(lower, "single"):
        room_type = "Single"
    elif _has_word(lower, "triple"):
        room_type = "Triple"
    elif _has_word(lower, "double", "twin"):
        room_type = "Double"
    elif _has_word(lower, "shared", "sharing"):
        room_type = "Shared"

    gender = None
    if _has_word(lower, "girls", "girl", "female", "women"):
        gender = "Girls"
    elif _has_word(lower, "boys", "boy", "male", "men"):
        gender = "Boys"

    amenities: list[str] = []
    for canonical, aliases in KNOWN_AMENITIES.items():
        if _has_word(lower, *aliases):
            # Only add "security" as hard amenity filter if user explicitly asks "with security/cctv", not just "safe accommodation"
            if canonical == "security" and not any(k in lower for k in ("with security", "cctv", "biometric")) and not _has_word(lower, "security"):
                continue
            if canonical == "meals" and _has_word(lower, "mess", "tiffin", "meal", "meals"):
                continue
            amenities.append(canonical.title() if canonical != "wi-fi" else "Wi-Fi")

    hobbies = [h.title() for h in KNOWN_HOBBIES if re.search(rf"\b{re.escape(h)}\b", lower)]
    if "Programming" in hobbies and "Coding" not in hobbies:
        hobbies.append("Coding")

    sleep = None
    if any(w in lower for w in ("early riser", "morning person", "early sleeper", "wakes up early")):
        sleep = "Early riser"
    elif any(w in lower for w in ("night owl", "late night", "sleeps late")):
        sleep = "Night owl"
    elif "flexible sleep" in lower:
        sleep = "Flexible"

    study = None
    if any(w in lower for w in ("quiet study", "quietly", "silent study", "peaceful study")):
        study = "Quiet study"
    elif any(w in lower for w in ("group study", "collaborative")):
        study = "Group study"

    diet = None
    if any(w in lower for w in ("non-veg", "non veg", "non-vegetarian", "non vegetarian")):
        diet = "Non-Vegetarian"
    elif _has_word(lower, "vegetarian", "pure veg", "veg only", "veg mess", "veg"):
        diet = "Vegetarian"

    cleanliness = None
    if any(w in lower for w in ("very clean", "super clean", "neat")):
        cleanliness = "Very Clean"
    elif _has_word(lower, "clean"):
        cleanliness = "Clean"

    meal_options = [m.title() for m in ("breakfast", "lunch", "dinner") if _has_word(lower, m)]

    course = None
    for canonical_course, aliases in COURSE_KEYWORDS.items():
        if _has_word(lower, *(a.strip() for a in aliases)):
            course = canonical_course.title()
            break

    # Intent detection (using word boundaries so "room" never matches "roommate")
    has_combo = any(
        p in lower
        for p in (
            "combination",
            "complete living",
            "complete setup",
            "full living",
            "living setup",
            "living package",
            "package",
            "all in one",
            "room + mess",
            "room and mess",
            "hostel and mess",
        )
    )
    has_compare = _has_word(lower, "compare", "comparison", "versus", "vs") or "difference between" in lower
    has_room = _has_word(lower, "room", "rooms", "hostel", "hostels", "pg", "stay", "stays", "accommodation", "flat", "flats")
    has_roommate = _has_word(lower, "roommate", "roommates", "flatmate", "flatmates", "partner", "compatible")
    has_mess = _has_word(lower, "mess", "tiffin", "dining", "meal", "meals", "lunch", "dinner", "breakfast") or any(
        p in lower for p in ("food service", "food option", "food options")
    )
    has_product = _has_word(lower, "product", "products", "marketplace", "laptop", "lamp", "bed", "mattress", "book", "books", "textbook", "cycle", "chair", "buy")
    has_budget_manage = _has_word(lower, "manage", "breakdown", "afford") or any(
        p in lower for p in ("monthly living budget", "budget plan", "plan my budget")
    )

    if has_combo:
        intent = "combination"
    elif has_compare and (has_room or not (has_mess or has_roommate)):
        intent = "room_compare"
    elif has_roommate and not has_room:
        intent = "roommate_search"
    elif has_mess and not has_room:
        intent = "mess_search"
    elif has_product and not (has_room or has_mess):
        intent = "product_search"
    elif has_budget_manage and not has_room:
        intent = "budget_plan"
    elif has_room:
        intent = "room_search"
    elif any(w in lower for w in ("hello", "hi ", "hey", "help", "what can you do")) and len(lower.strip()) < 30:
        intent = "greeting"
    elif context.get("last_intent"):
        intent = "follow_up"
    elif priorities or budget or location:
        intent = "combination"
    else:
        intent = "greeting"

    uses_previous_location = any(w in lower for w in ("nearby", "same area", "same city", "there", "around here", "near me"))

    return {
        "intent": intent,
        "location": location,
        "max_budget": budget,
        "strict_budget": strict_budget,
        "max_distance_km": max_distance_km,
        "room_type": room_type,
        "gender": gender,
        "amenities": amenities,
        "hobbies": hobbies,
        "sleep": sleep,
        "study": study,
        "diet": diet,
        "cleanliness": cleanliness,
        "meal_options": meal_options,
        "course": course,
        "priorities": priorities,
        "product_query": message if intent == "product_search" else None,
        "uses_previous_location": uses_previous_location,
    }


def _merge_parsed(rule_parsed: dict[str, Any], llm_parsed: dict[str, Any] | None) -> dict[str, Any]:
    if not llm_parsed:
        return rule_parsed

    merged = dict(rule_parsed)
    valid_intents = {
        "room_search",
        "room_compare",
        "roommate_search",
        "mess_search",
        "combination",
        "product_search",
        "budget_plan",
        "follow_up",
        "greeting",
    }
    if llm_parsed.get("intent") in valid_intents and rule_parsed["intent"] in {"follow_up", "greeting"}:
        merged["intent"] = llm_parsed["intent"]

    for scalar_key in ("location", "room_type", "gender", "sleep", "study", "diet", "cleanliness", "product_query"):
        if not merged.get(scalar_key) and llm_parsed.get(scalar_key):
            merged[scalar_key] = llm_parsed[scalar_key]

    if merged.get("max_budget") is None and isinstance(llm_parsed.get("max_budget"), (int, float)):
        merged["max_budget"] = float(llm_parsed["max_budget"])
        merged["strict_budget"] = bool(llm_parsed.get("strict_budget", True))

    if merged.get("max_distance_km") is None and isinstance(llm_parsed.get("max_distance_km"), (int, float)):
        merged["max_distance_km"] = float(llm_parsed["max_distance_km"])

    for list_key in ("amenities", "hobbies", "meal_options", "priorities"):
        existing = list(merged.get(list_key) or [])
        for val in llm_parsed.get(list_key) or []:
            if isinstance(val, str) and val.strip() and val.strip() not in existing:
                existing.append(val.strip())
        merged[list_key] = existing

    return merged


def _load_or_create_session(db: Session, user_id: int, conversation_id: str, reset: bool) -> AIChatSession:
    session_key = f"{user_id}:{conversation_id}"
    session = db.query(AIChatSession).filter(AIChatSession.session_key == session_key).first()
    if not session:
        session = AIChatSession(session_key=session_key, user_id=user_id, context_json="{}", history_json="[]")
        db.add(session)
        db.commit()
        db.refresh(session)
    elif reset:
        session.context_json = "{}"
        session.history_json = "[]"
        db.commit()
        db.refresh(session)
    return session


def _update_context(
    prev: dict[str, Any],
    parsed: dict[str, Any],
    active_location: str | None,
    raw_message: str,
) -> tuple[dict[str, Any], str]:
    ctx = dict(prev)
    raw_intent = parsed["intent"]
    lower_msg = raw_message.lower()

    # Determine resolved intent
    if raw_intent == "follow_up":
        resolved_intent = ctx.get("last_intent") or "combination"
    else:
        resolved_intent = raw_intent

    if any(p in lower_msg for p in ("anywhere", "all cities", "all locations", "any location")):
        ctx.pop("location", None)

    # Location resolution
    if parsed.get("location"):
        if parsed["location"].lower() == "campus" and ctx.get("location"):
            pass
        else:
            ctx["location"] = parsed["location"]
    elif parsed.get("uses_previous_location") and not ctx.get("location") and active_location:
        ctx["location"] = active_location.split(",")[0].strip()
    elif raw_intent == "follow_up" and ctx.get("location"):
        pass
    elif raw_intent in {"mess_search", "combination"} and parsed.get("uses_previous_location") and ctx.get("location"):
        pass
    elif raw_intent in {"room_search", "mess_search"} and not parsed.get("location") and not parsed.get("uses_previous_location"):
        if not any(w in lower_msg for w in ("under", "below", "cheapest", "safe", "safety", "single", "double", "triple")):
            ctx.pop("location", None)

    # Scoped budgets so room budget doesn't pollute mess budget and vice-versa
    budget = parsed.get("max_budget")
    if budget is not None:
        if resolved_intent == "room_search":
            ctx["room_budget"] = budget
            ctx["room_strict_budget"] = parsed.get("strict_budget", True)
        elif resolved_intent == "mess_search":
            ctx["mess_budget"] = budget
            ctx["mess_strict_budget"] = parsed.get("strict_budget", True)
        elif resolved_intent in {"combination", "budget_plan"}:
            ctx["total_budget"] = budget
            ctx["total_strict_budget"] = parsed.get("strict_budget", True)
        elif resolved_intent == "roommate_search":
            ctx["roommate_budget"] = int(budget)
        elif resolved_intent == "product_search":
            ctx["product_budget"] = budget

    if parsed.get("room_type"):
        ctx["room_type"] = parsed["room_type"]
    elif "affordability" in (parsed.get("priorities") or []):
        ctx.pop("room_type", None)

    if parsed.get("gender"):
        ctx["gender"] = parsed["gender"]
    if parsed.get("amenities"):
        ctx["amenities"] = parsed["amenities"]
    if parsed.get("max_distance_km") is not None:
        ctx["max_distance_km"] = parsed["max_distance_km"]
    if parsed.get("hobbies"):
        ctx["hobbies"] = parsed["hobbies"]
    if parsed.get("sleep"):
        ctx["sleep"] = parsed["sleep"]
    if parsed.get("study"):
        ctx["study"] = parsed["study"]
    if parsed.get("diet"):
        ctx["diet"] = parsed["diet"]
    if parsed.get("cleanliness"):
        ctx["cleanliness"] = parsed["cleanliness"]
    if parsed.get("meal_options"):
        ctx["meal_options"] = parsed["meal_options"]
    if parsed.get("course"):
        ctx["course"] = parsed["course"]
    if parsed.get("priorities"):
        ctx["priorities"] = parsed["priorities"]

    if resolved_intent != "greeting":
        ctx["last_intent"] = resolved_intent
    return ctx, resolved_intent


async def run_ai_chat(
    db: Session,
    *,
    user_id: int,
    message: str,
    conversation_id: str = "default",
    reset: bool = False,
    active_location: str | None = None,
) -> dict[str, Any]:
    config = load_config()
    provider = OpenAIProvider(
        endpoint=config.azure_openai_endpoint,
        api_key=config.azure_openai_api_key,
        deployment=config.azure_openai_deployment,
        openai_api_key=config.openai_api_key,
        openai_model=config.openai_model,
    )

    session = _load_or_create_session(db, user_id, conversation_id, reset)
    prev_context: dict[str, Any] = json.loads(session.context_json or "{}")
    history: list[dict[str, str]] = json.loads(session.history_json or "[]")

    rule_parsed = parse_query_rule_based(message, prev_context, db)
    llm_parsed = await provider.extract_requirements(message, prev_context, history)
    parsed = _merge_parsed(rule_parsed, llm_parsed)

    ctx, intent = _update_context(prev_context, parsed, active_location, message)

    # Load user's saved roommate profile as baseline fallback when not overridden in chat
    user_profile = db.query(RoommateProfile).filter(RoommateProfile.user_id == user_id).first()

    rooms: list[dict[str, Any]] = []
    roommates: list[dict[str, Any]] = []
    mess_options: list[dict[str, Any]] = []
    combinations: list[dict[str, Any]] = []
    products: list[dict[str, Any]] = []
    alternatives: list[dict[str, Any]] = []
    warnings: list[str] = []
    suggestions: list[str] = []
    weights_used: dict[str, float] | None = None

    effective_location = parsed.get("location") or ctx.get("location")
    effective_priorities = parsed.get("priorities") or ctx.get("priorities") or []

    if intent == "room_search":
        max_budget = parsed.get("max_budget") if parsed.get("max_budget") is not None else ctx.get("room_budget")
        res = search_rooms(
            db,
            RoomSearchCriteria(
                location=effective_location,
                max_budget=max_budget,
                strict_budget=parsed.get("strict_budget", ctx.get("room_strict_budget", True)),
                room_type=parsed.get("room_type") or ctx.get("room_type"),
                amenities=parsed.get("amenities") or ctx.get("amenities"),
                max_distance_km=parsed.get("max_distance_km") if parsed.get("max_distance_km") is not None else ctx.get("max_distance_km"),
                gender=parsed.get("gender") or ctx.get("gender"),
                safety_priority="safety" in effective_priorities,
                affordability_priority="affordability" in effective_priorities,
                location_priority="location" in effective_priorities,
            ),
        )
        rooms = res["rooms"]
        alternatives = res["alternatives"]
        if rooms:
            top = rooms[0]
            loc_label = f" in {effective_location}" if effective_location else ""
            budget_label = f" under ₹{int(max_budget):,}" if max_budget else ""
            reply = (
                f"Found {len(rooms)} matching room option(s){loc_label}{budget_label}. "
                f"Top pick: {top['name']} ({top['roomType']}) at ₹{int(top['monthlyRent']):,}/month in {top['location']} "
                f"({top['distanceKm']:.1f} km from {top['campusLandmark']}, safety {top['safetyScore']}/100)."
            )
            suggestions = ["Find a mess nearby", "Vegetarian only", "Now find the best complete combination"]
        else:
            if alternatives:
                alt = alternatives[0]
                diff_text = "; ".join(alt["differences"]) if alt["differences"] else "closest available option"
                reply = (
                    "No exact room match found"
                    + (f" in {effective_location}" if effective_location else "")
                    + (f" under ₹{int(max_budget):,}" if max_budget else "")
                    + f". Closest alternative: {alt['name']} ({alt['roomType']}) at ₹{int(alt['monthlyRent']):,}/month ({diff_text})."
                )
            else:
                reply = "No rooms matched those filters in the database. Try widening your budget or checking another city."
            suggestions = ["Increase room budget by ₹2,000", "Show all verified rooms", "Find the best complete combination"]

    elif intent == "room_compare":
        res = search_rooms(
            db,
            RoomSearchCriteria(
                location=effective_location,
                max_budget=parsed.get("max_budget") or ctx.get("room_budget"),
                strict_budget=False,
                safety_priority="safety" in effective_priorities,
                affordability_priority="affordability" in effective_priorities,
            ),
            limit=4,
        )
        rooms = res["rooms"]
        if len(rooms) >= 2:
            cheapest = min(rooms, key=lambda r: r["monthlyRent"])
            safest = max(rooms, key=lambda r: r["safetyScore"])
            closest = min(rooms, key=lambda r: r["distanceKm"])
            reply = (
                f"Compared {len(rooms)} verified stays"
                + (f" in {effective_location}" if effective_location else "")
                + f": Cheapest is {cheapest['name']} (₹{int(cheapest['monthlyRent']):,}/mo), "
                f"safest is {safest['name']} (Safety {safest['safetyScore']}/100), "
                f"and closest to campus is {closest['name']} ({closest['distanceKm']:.1f} km)."
            )
        elif rooms:
            reply = f"Found 1 stay to inspect: {rooms[0]['name']} at ₹{int(rooms[0]['monthlyRent']):,}/mo."
        else:
            reply = "No rooms available to compare for that criteria."
        suggestions = ["Find the cheapest option", "Prioritize safety", "Best complete living combination"]

    elif intent == "roommate_search":
        hobbies = parsed.get("hobbies") or ctx.get("hobbies") or (split_pipe_or_comma(user_profile.hobbies) if user_profile and user_profile.hobbies else None)
        sleep = parsed.get("sleep") or ctx.get("sleep") or (user_profile.sleep if user_profile and user_profile.sleep else None)
        study = parsed.get("study") or ctx.get("study") or (user_profile.study if user_profile and user_profile.study else None)
        diet = parsed.get("diet") or ctx.get("diet") or (user_profile.diet if user_profile and user_profile.diet else None)
        clean = parsed.get("cleanliness") or ctx.get("cleanliness") or (user_profile.cleanliness if user_profile and user_profile.cleanliness else None)
        rm_budget = int(parsed["max_budget"]) if parsed.get("max_budget") else ctx.get("roommate_budget")
        res = search_roommates(
            db,
            current_user_id=user_id,
            hobbies=hobbies,
            sleep=sleep,
            study=study,
            diet=diet,
            cleanliness=clean,
            budget_max=rm_budget,
            location=effective_location,
            course=parsed.get("course") or ctx.get("course"),
        )
        roommates = res["matches"]
        alternatives = res["alternatives"]
        if roommates:
            top = roommates[0]
            reply = (
                f"Found {len(roommates)} compatible roommate match(es). "
                f"Top match: {top['name']} ({top['compatibilityScore']}% compatibility · {top['course']}, {top['budget']}) — {top['explanation']}."
            )
            suggestions = ["Find a room for us in Kanpur", "Now find the best complete combination", "Filter by early riser"]
        else:
            if alternatives:
                alt = alternatives[0]
                reply = (
                    f"No exact roommate match for all criteria; closest profile is {alt['name']} "
                    f"({alt['compatibilityScore']}% compatibility, hobbies: {', '.join(alt['hobbies'])})."
                )
            else:
                reply = "No student roommate profiles matched those filters yet."
            suggestions = ["Show all roommates", "Find a room near campus", "Best complete living combination"]

    elif intent == "mess_search":
        mess_budget = parsed.get("max_budget") if parsed.get("max_budget") is not None else ctx.get("mess_budget")
        diet = parsed.get("diet") or ctx.get("diet")
        meal_opts = parsed.get("meal_options") or ctx.get("meal_options")
        res = search_mess(
            db,
            location=effective_location,
            max_budget=mess_budget,
            strict_budget=parsed.get("strict_budget", ctx.get("mess_strict_budget", True)),
            diet=diet,
            meal_options=meal_opts,
            max_distance_km=parsed.get("max_distance_km") or ctx.get("max_distance_km"),
        )
        mess_options = res["messOptions"]
        alternatives = res["alternatives"]
        if mess_options:
            top = mess_options[0]
            loc_label = f" near {effective_location}" if effective_location else ""
            diet_label = f" ({diet})" if diet else ""
            reply = (
                f"Found {len(mess_options)} mess service(s){loc_label}{diet_label}. "
                f"Top option: {top['name']} at ₹{int(top['monthlyCost']):,}/month ({top['dietType']}, {top['distanceKm']:.1f} km away, rating {top['rating']:.1f}/5)."
            )
            suggestions = ["Vegetarian only", "Under ₹2,500", "Now find the best complete combination"]
        else:
            if alternatives:
                alt = alternatives[0]
                diff = "; ".join(alt["differences"]) if alt["differences"] else "closest mess option"
                reply = (
                    "No exact mess match found"
                    + (f" near {effective_location}" if effective_location else "")
                    + f". Closest option: {alt['name']} at ₹{int(alt['monthlyCost']):,}/month ({diff})."
                )
            else:
                reply = "No mess plans matched those filters."
            suggestions = ["Show all mess plans", "Best complete living combination"]

    elif intent == "product_search":
        products = search_products(
            db,
            query_text=parsed.get("product_query") or message,
            max_price=parsed.get("max_budget") or ctx.get("product_budget"),
            location=effective_location,
        )
        if products:
            top = products[0]
            reply = f"Found {len(products)} marketplace item(s). Top match: {top['title']} at ₹{int(top['price']):,} ({top['condition']}, {top['stock']} in stock at {top['location']})."
        else:
            reply = "No active marketplace products matched that query."
        suggestions = ["Show study essentials under ₹1,500", "Best complete living combination"]

    elif intent in {"combination", "budget_plan"}:
        total_budget = parsed.get("max_budget") if parsed.get("max_budget") is not None else ctx.get("total_budget")
        # If user asked for a room budget earlier (e.g. room under 8000) and then asks "best complete combination" without a total budget,
        # keep room filter <= room_budget rather than wrongly capping total living cost at 8000!
        room_budget_cap = ctx.get("room_budget") if total_budget is None else None
        res = calculate_combinations(
            db,
            max_monthly_cost=total_budget,
            strict_budget=parsed.get("strict_budget", ctx.get("total_strict_budget", True)) if total_budget is not None else False,
            location=effective_location,
            hobbies=parsed.get("hobbies") or ctx.get("hobbies"),
            sleep=parsed.get("sleep") or ctx.get("sleep"),
            study=parsed.get("study") or ctx.get("study"),
            diet=parsed.get("diet") or ctx.get("diet"),
            cleanliness=parsed.get("cleanliness") or ctx.get("cleanliness"),
            amenities=parsed.get("amenities") or ctx.get("amenities"),
            room_type=parsed.get("room_type") or ctx.get("room_type"),
            gender=parsed.get("gender") or ctx.get("gender"),
            priorities=effective_priorities,
            current_user_id=user_id,
        )
        combinations = res["combinations"]
        if room_budget_cap is not None and combinations:
            filtered = [c for c in combinations if c["monthlyCost"]["room"] <= room_budget_cap + 500]
            if filtered:
                combinations = filtered
        alternatives = res["alternatives"]
        weights_used = res["weightsUsed"]
        if combinations:
            best = combinations[0]
            rem_text = f", leaving ₹{int(best['remainingBudget']):,}/mo remaining" if best["remainingBudget"] is not None else ""
            reply = (
                "Best complete living combination"
                + (f" in {effective_location}" if effective_location else "")
                + f": {best['room']['name']} + {best['roommate']['name']} ({best['roommate']['match']}% match) + {best['mess']['name']}. "
                f"Total monthly cost: ₹{int(best['monthlyCost']['total']):,}/mo{rem_text} (Score {best['decisionScore']}/100, Safety {best['safetyScore']}/100)."
            )
            if intent == "budget_plan" and best["remainingBudget"] is not None and best["remainingBudget"] > 0:
                products = search_products(db, max_price=best["remainingBudget"], limit=2)
            suggestions = ["I need the cheapest option", "Safety is most important", "I want to stay close to college"]
        else:
            reply = res["explanation"] or "No complete living combination matched all current constraints."
            if alternatives:
                warnings.append("No package fits inside the strict monthly budget; showing closest alternatives.")
            suggestions = ["Increase budget to ₹10,000", "Increase budget to ₹15,000", "Find rooms only under ₹5,000"]

    else:
        reply = (
            "Ask me to find rooms (e.g., 'Find a room in Kanpur under ₹5,000 with Wi-Fi'), "
            "compatible roommates ('Find a roommate who enjoys cricket, gaming and coding'), "
            "mess plans ('Vegetarian mess near campus under ₹3,000'), or a complete living combination."
        )
        suggestions = [
            "Find a room in Kanpur under ₹5,000 with Wi-Fi",
            "Find a roommate who enjoys cricket, gaming and coding",
            "Find the best complete living combination under ₹12,000",
        ]

    # Persist conversation context & bounded recent history
    history = (history + [{"role": "user", "text": message}, {"role": "assistant", "text": reply}])[-10:]
    session.context_json = json.dumps(ctx, ensure_ascii=False)[:3900]
    session.history_json = json.dumps(history, ensure_ascii=False)[:7900]
    db.add(session)
    db.commit()

    return {
        "reply": reply,
        "conversationId": conversation_id,
        "intent": intent,
        "aiMode": provider.mode_label,
        "extractedRequirements": {k: v for k, v in parsed.items() if v not in (None, [], False)},
        "context": ctx,
        "weightsUsed": weights_used,
        "rooms": rooms,
        "roommates": roommates,
        "messOptions": mess_options,
        "combinations": combinations,
        "products": products,
        "alternatives": alternatives,
        "warnings": warnings,
        "suggestions": suggestions,
    }
