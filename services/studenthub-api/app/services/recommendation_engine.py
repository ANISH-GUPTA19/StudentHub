from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models.entities import Feedback, Hostel, MessPlan, Product, Room, RoommateProfile, User

DEFAULT_WEIGHTS: dict[str, float] = {
    "budget_suitability": 0.30,
    "location": 0.20,
    "room_quality": 0.15,
    "roommate_compatibility": 0.15,
    "safety": 0.10,
    "food_compatibility": 0.10,
}

AMENITY_ALIASES: dict[str, tuple[str, ...]] = {
    "wi-fi": ("wi-fi", "wifi", "internet", "broadband", "fiber"),
    "meals": ("meals", "food", "tiffin", "mess", "dining"),
    "security": ("security", "cctv", "biometric", "warden", "guard"),
    "laundry": ("laundry", "washing"),
    "parking": ("parking", "cycle parking"),
    "study room": ("study room", "study desk", "study lounge", "library"),
    "gym": ("gym", "fitness"),
    "ac": ("ac", "air conditioning"),
    "ro water": ("ro water", "ro drinking water", "water purifier"),
}

HOBBY_SYNONYMS: dict[str, str] = {
    "programming": "coding",
    "code": "coding",
    "software": "coding",
    "developer": "coding",
    "games": "gaming",
    "video games": "gaming",
    "esports": "gaming",
    "fifa": "gaming",
    "books": "reading",
    "novels": "reading",
    "fitness": "gym",
    "workout": "gym",
    "songs": "music",
    "singing": "music",
    "guitar": "music",
    "sketching": "painting",
    "art": "painting",
}


def normalize_token(value: str) -> str:
    cleaned = value.strip().lower()
    return HOBBY_SYNONYMS.get(cleaned, cleaned)


def split_pipe_or_comma(raw: str | None) -> list[str]:
    if not raw:
        return []
    sep = "|" if "|" in raw else ","
    return [part.strip() for part in raw.split(sep) if part.strip()]


def compute_weights(priorities: list[str] | None = None) -> dict[str, float]:
    weights = dict(DEFAULT_WEIGHTS)
    if not priorities:
        return weights

    boosts: dict[str, float] = {
        "affordability": "budget_suitability",
        "budget": "budget_suitability",
        "cheapest": "budget_suitability",
        "safety": "safety",
        "location": "location",
        "distance": "location",
        "compatibility": "roommate_compatibility",
        "roommate": "roommate_compatibility",
        "room_quality": "room_quality",
        "amenities": "room_quality",
        "food": "food_compatibility",
        "mess": "food_compatibility",
    }
    for priority in priorities:
        target = boosts.get(priority.lower())
        if target:
            weights[target] += 0.25

    total = sum(weights.values())
    return {k: round(v / total, 4) for k, v in weights.items()}


def _location_match_score(target_location: str | None, *fields: str) -> tuple[bool, float]:
    if not target_location or not target_location.strip():
        return True, 1.0
    query = target_location.strip().lower()
    haystack = " ".join(f for f in fields if f).lower()
    if query in {"campus", "near campus", "college", "near college"}:
        if any(k in haystack for k in ("campus", "iit", "aitd", "university", "institutional", "coaching")):
            return True, 1.0
        return False, 0.25

    tokens = [t.strip(" ,.") for t in query.split() if len(t.strip(" ,.")) >= 2 and t.strip(" ,.") not in {"near", "in", "at", "road", "uttar", "pradesh"}]
    if not tokens:
        return True, 1.0
    if query in haystack:
        return True, 1.0
    matched = sum(1 for t in tokens if t in haystack)
    if matched > 0:
        return True, round(0.6 + 0.4 * (matched / len(tokens)), 2)
    return False, 0.0


def _amenity_matches(requested: str, available_amenities: list[str]) -> bool:
    req = requested.strip().lower()
    aliases = AMENITY_ALIASES.get(req, (req,))
    avail_lower = [a.lower() for a in available_amenities]
    return any(any(alias in item for alias in aliases) for item in avail_lower)


def _compute_safety_score(hostel: Hostel, amenities: list[str]) -> tuple[int, list[str]]:
    features = split_pipe_or_comma(hostel.safety_features)
    base = hostel.safety_score if hostel.safety_score else round(hostel.rating * 17)
    bonus = 0
    if hostel.verified and base < 85:
        bonus += 4
    if _amenity_matches("security", amenities) and not features:
        bonus += 6
    score = min(100, max(40, base + bonus))
    if not features and _amenity_matches("security", amenities):
        features = ["Security / CCTV verified"]
    return score, features


def _compute_essentials_cost(amenities: list[str]) -> float:
    has_wifi = _amenity_matches("wi-fi", amenities)
    has_laundry = _amenity_matches("laundry", amenities)
    cost = 1200.0
    if not has_wifi:
        cost += 400.0
    if not has_laundry:
        cost += 300.0
    return cost


def _room_type_matches(requested: str | None, actual: str) -> bool:
    if not requested or requested.lower() in {"all", "any"}:
        return True
    req = requested.lower()
    act = (actual or "").lower()
    if req in act:
        return True
    if req == "shared" and any(k in act for k in ("double", "triple", "shared")):
        return True
    if "double" in req and ("double" in act or "shared" in act):
        return True
    if "triple" in req and "triple" in act:
        return True
    return False


@dataclass
class RoomSearchCriteria:
    location: str | None = None
    max_budget: float | None = None
    strict_budget: bool = True
    room_type: str | None = None
    amenities: list[str] | None = None
    max_distance_km: float | None = None
    gender: str | None = None
    safety_priority: bool = False
    affordability_priority: bool = False
    location_priority: bool = False
    available_only: bool = True


def search_rooms(db: Session, criteria: RoomSearchCriteria, limit: int = 6) -> dict[str, Any]:
    hostels = db.query(Hostel).options(joinedload(Hostel.rooms)).all()
    requested_amenities = [a.strip() for a in (criteria.amenities or []) if a.strip()]

    candidates: list[dict[str, Any]] = []
    near_misses: list[dict[str, Any]] = []

    for hostel in hostels:
        amenities = split_pipe_or_comma(hostel.amenities)
        safety_score, safety_features = _compute_safety_score(hostel, amenities)
        loc_matched, loc_ratio = _location_match_score(
            criteria.location, hostel.city, hostel.area, hostel.location, hostel.address, hostel.campus_landmark
        )

        gender_ok = True
        if criteria.gender and criteria.gender.lower() not in {"any", "all"}:
            hp = (hostel.gender_preference or "Any").lower()
            gender_ok = hp == "any" or hp == criteria.gender.lower()

        rooms = sorted(hostel.rooms, key=lambda r: r.monthly_rent) if hostel.rooms else []
        if not rooms:
            rooms = [
                Room(
                    id=0,
                    hostel_id=hostel.id,
                    room_number="101",
                    room_type=hostel.room_type,
                    capacity=hostel.capacity,
                    occupied=hostel.occupied,
                    monthly_rent=hostel.rent,
                    security_deposit=hostel.security_deposit,
                    is_available=hostel.is_available and hostel.available_rooms > 0,
                )
            ]

        # Pick best matching room within this hostel so each hostel shows its best-fit option
        best_room: Room | None = None
        best_alt_room: Room | None = None
        for r in rooms:
            avail = r.is_available and r.occupied < r.capacity and hostel.is_available
            if criteria.available_only and not avail:
                continue
            if criteria.room_type and not _room_type_matches(criteria.room_type, r.room_type):
                continue
            if criteria.max_budget is not None and criteria.strict_budget and r.monthly_rent > criteria.max_budget:
                if best_alt_room is None or r.monthly_rent < best_alt_room.monthly_rent:
                    best_alt_room = r
                continue
            best_room = r
            break

        chosen = best_room or best_alt_room or rooms[0]
        avail_now = chosen.is_available and chosen.occupied < chosen.capacity and hostel.is_available
        amenity_hits = [req for req in requested_amenities if _amenity_matches(req, amenities)]
        amenity_misses = [req for req in requested_amenities if not _amenity_matches(req, amenities)]
        dist_ok = criteria.max_distance_km is None or hostel.distance_km <= criteria.max_distance_km

        budget_ok = criteria.max_budget is None or chosen.monthly_rent <= criteria.max_budget
        type_ok = _room_type_matches(criteria.room_type, chosen.room_type)
        avail_ok = (not criteria.available_only) or avail_now
        amenities_ok = len(amenity_misses) == 0

        exact_match = loc_matched and budget_ok and type_ok and avail_ok and amenities_ok and dist_ok and gender_ok

        # Dynamic ranking score
        budget_score = 80.0
        if criteria.max_budget:
            if chosen.monthly_rent <= criteria.max_budget:
                headroom = (criteria.max_budget - chosen.monthly_rent) / max(criteria.max_budget, 1.0)
                budget_score = min(100.0, 75.0 + headroom * 35.0)
            else:
                over_ratio = (chosen.monthly_rent - criteria.max_budget) / max(criteria.max_budget, 1.0)
                budget_score = max(0.0, 60.0 - over_ratio * 100.0)
        elif criteria.affordability_priority:
            budget_score = max(10.0, 100.0 - (chosen.monthly_rent / 160.0))

        distance_score = max(20.0, 100.0 - hostel.distance_km * 18.0)
        location_score = (loc_ratio * 70.0) + (distance_score * 0.30)
        amenity_score = (len(amenity_hits) / len(requested_amenities) * 100.0) if requested_amenities else min(100.0, len(amenities) * 18.0)
        quality_score = (hostel.rating / 5.0 * 65.0) + (amenity_score * 0.35)

        w_budget = 0.42 if criteria.affordability_priority else 0.28
        w_loc = 0.38 if criteria.location_priority else 0.25
        w_safety = 0.36 if criteria.safety_priority else 0.17
        w_quality = 1.0 - (w_budget + w_loc + w_safety)
        score = round(
            w_budget * budget_score + w_loc * location_score + w_safety * safety_score + max(0.1, w_quality) * quality_score
        )

        reasons: list[str] = []
        differences: list[str] = []
        if criteria.max_budget is not None:
            if chosen.monthly_rent <= criteria.max_budget:
                reasons.append(f"₹{int(chosen.monthly_rent):,}/mo fits within your ₹{int(criteria.max_budget):,} budget")
            else:
                differences.append(f"₹{int(chosen.monthly_rent - criteria.max_budget):,} above your ₹{int(criteria.max_budget):,} budget")
        else:
            reasons.append(f"Rent ₹{int(chosen.monthly_rent):,}/mo ({chosen.room_type})")

        if criteria.location:
            if loc_matched:
                reasons.append(f"Located in {hostel.location or hostel.area} ({hostel.distance_km:.1f} km from {hostel.campus_landmark})")
            else:
                differences.append(f"Located in {hostel.location or hostel.area} instead of {criteria.location}")
        else:
            reasons.append(f"{hostel.distance_km:.1f} km from {hostel.campus_landmark}")

        if amenity_hits:
            reasons.append(f"Includes requested {', '.join(amenity_hits)}")
        if amenity_misses:
            differences.append(f"Missing {', '.join(amenity_misses)}")
        if not dist_ok and criteria.max_distance_km is not None:
            differences.append(f"{hostel.distance_km:.1f} km exceeds {criteria.max_distance_km:.1f} km distance limit")
        if not type_ok and criteria.room_type:
            differences.append(f"Room type is {chosen.room_type} (requested {criteria.room_type})")
        if not gender_ok and criteria.gender:
            differences.append(f"Gender policy is {hostel.gender_preference}")
        if safety_score >= 85:
            reasons.append(f"Safety {safety_score}/100 ({', '.join(safety_features[:2])})")

        payload = {
            "id": str(hostel.id),
            "hostelId": str(hostel.id),
            "roomId": str(chosen.id) if chosen.id else None,
            "roomNumber": chosen.room_number,
            "name": hostel.name,
            "roomType": chosen.room_type,
            "monthlyRent": chosen.monthly_rent,
            "securityDeposit": chosen.security_deposit or hostel.security_deposit,
            "otherCharges": hostel.other_charges,
            "location": hostel.location or hostel.area,
            "area": hostel.area,
            "city": hostel.city or hostel.area,
            "campusLandmark": hostel.campus_landmark or hostel.area,
            "distanceKm": hostel.distance_km,
            "transportCost": hostel.transport_cost,
            "amenities": amenities,
            "availability": f"{hostel.available_rooms} rooms ({max(0, chosen.capacity - chosen.occupied)} spots left)" if avail_now else "Waitlist",
            "availableRooms": hostel.available_rooms,
            "isAvailable": avail_now,
            "rating": hostel.rating,
            "verified": hostel.verified,
            "safetyScore": safety_score,
            "safetyFeatures": safety_features,
            "genderPreference": hostel.gender_preference,
            "image": hostel.image_url,
            "matchScore": score,
            "whyMatches": reasons,
            "differences": differences,
        }

        if exact_match:
            candidates.append(payload)
        else:
            near_misses.append(payload)

    candidates.sort(key=lambda item: (item["matchScore"], -item["monthlyRent"], item["safetyScore"]), reverse=True)
    # Closest alternatives: prefer matching location first, then lowest difference/highest score
    near_misses.sort(
        key=lambda item: (
            len(item["differences"]),
            -_location_match_score(criteria.location, item["city"], item["area"], item["location"], item["campusLandmark"])[1],
            item["monthlyRent"],
        )
    )

    return {
        "exactMatchesFound": len(candidates) > 0,
        "rooms": candidates[:limit],
        "alternatives": near_misses[:3] if not candidates else [],
        "totalMatches": len(candidates),
    }


def search_roommates(
    db: Session,
    *,
    current_user_id: int | None = None,
    hobbies: list[str] | None = None,
    sleep: str | None = None,
    study: str | None = None,
    diet: str | None = None,
    cleanliness: str | None = None,
    budget_max: int | None = None,
    location: str | None = None,
    course: str | None = None,
    preference: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    current_profile = (
        db.query(RoommateProfile).filter(RoommateProfile.user_id == current_user_id).first()
        if current_user_id is not None
        else None
    )

    req_hobbies = [normalize_token(h) for h in (hobbies or []) if h.strip()]
    if not req_hobbies and current_profile and current_profile.hobbies:
        req_hobbies = [normalize_token(h) for h in split_pipe_or_comma(current_profile.hobbies)]

    req_sleep = (sleep or (current_profile.sleep if current_profile else "") or "").strip()
    req_study = (study or (current_profile.study if current_profile else "") or "").strip()
    req_diet = (diet or (current_profile.diet if current_profile else "") or "").strip()
    req_clean = (cleanliness or (current_profile.cleanliness if current_profile else "") or "").strip()
    req_budget = budget_max or (current_profile.budget if current_profile and current_profile.budget > 0 else None)
    req_location = (location or (current_profile.preferred_location if current_profile else "") or "").strip()
    req_pref = (preference or "").strip()

    query = db.query(RoommateProfile, User).join(User, RoommateProfile.user_id == User.id).filter(User.role == "student")
    if current_user_id is not None:
        query = query.filter(User.id != current_user_id)
    rows = query.all()

    exact_matches: list[dict[str, Any]] = []
    near_matches: list[dict[str, Any]] = []

    for profile, user in rows:
        cand_hobbies_raw = split_pipe_or_comma(profile.hobbies)
        cand_hobbies_norm = {normalize_token(h): h for h in cand_hobbies_raw}
        shared_interests = [cand_hobbies_norm[h] for h in req_hobbies if h in cand_hobbies_norm]
        # Remove duplicates preserving order
        shared_interests = list(dict.fromkeys(shared_interests))

        reasons: list[str] = []
        disagreements: list[str] = []

        # 1. Hobbies (30 pts)
        if req_hobbies:
            hobby_ratio = len(shared_interests) / len(set(req_hobbies))
            hobby_pts = round(30.0 * min(1.0, hobby_ratio))
            if shared_interests:
                reasons.append(f"Shared interests: {', '.join(shared_interests)}")
            else:
                disagreements.append("No matching hobbies")
        else:
            hobby_pts = 22 if cand_hobbies_raw else 10

        # 2. Sleep schedule (20 pts)
        if req_sleep and profile.sleep:
            rs = req_sleep.lower()
            cs = profile.sleep.lower()
            if rs == cs or rs in cs or cs in rs:
                sleep_pts = 20
                sleep_status = f"Aligned ({profile.sleep})"
                reasons.append(f"Same sleep schedule ({profile.sleep})")
            elif "flexible" in (rs, cs):
                sleep_pts = 14
                sleep_status = f"Flexible ({profile.sleep})"
                reasons.append(f"Adaptable sleep schedule ({profile.sleep})")
            else:
                sleep_pts = 0
                sleep_status = f"Differs ({profile.sleep} vs {req_sleep})"
                disagreements.append(f"Sleep schedule differs ({profile.sleep})")
        else:
            sleep_pts = 14
            sleep_status = profile.sleep or "Not specified"

        # 3. Study habits (15 pts)
        if req_study and profile.study:
            if req_study.lower() in profile.study.lower() or profile.study.lower() in req_study.lower():
                study_pts = 15
                study_status = f"Aligned ({profile.study})"
                reasons.append(f"Matching study style ({profile.study})")
            else:
                study_pts = 4
                study_status = f"Different ({profile.study})"
                disagreements.append(f"Study habit is {profile.study}")
        else:
            study_pts = 11
            study_status = profile.study or "Not specified"

        # 4. Diet compatibility (15 pts)
        if req_diet and profile.diet:
            rd = req_diet.lower()
            cd = profile.diet.lower()
            if rd == cd or ("veg" in rd and "non" not in rd and "veg" in cd and "non" not in cd):
                diet_pts = 15
                reasons.append(f"Same diet ({profile.diet})")
            elif "flexible" in cd:
                diet_pts = 10
            else:
                diet_pts = 0
                disagreements.append(f"Diet is {profile.diet}")
        else:
            diet_pts = 11

        # 5. Cleanliness & Lifestyle (10 pts)
        clean_pts = 7
        if req_clean and profile.cleanliness:
            if req_clean.lower() in profile.cleanliness.lower() or profile.cleanliness.lower() in req_clean.lower():
                clean_pts = 10
                reasons.append(f"Cleanliness: {profile.cleanliness}")
            elif "very clean" in req_clean.lower() and "moderate" in profile.cleanliness.lower():
                clean_pts = 3
                disagreements.append("Cleanliness standards differ")

        # 6. Budget & Location (10 pts)
        budget_pts = 4
        budget_status = f"₹{profile.budget:,}/mo" if profile.budget else "Flexible"
        if req_budget and profile.budget:
            if profile.budget <= req_budget:
                budget_pts = 6
                budget_status = f"Within ₹{req_budget:,} budget (₹{profile.budget:,}/mo)"
                reasons.append(f"Budget aligned (₹{profile.budget:,}/mo)")
            elif abs(profile.budget - req_budget) <= 1500:
                budget_pts = 4
                budget_status = f"Close to budget (₹{profile.budget:,}/mo)"
            else:
                budget_pts = 0
                budget_status = f"Higher budget (₹{profile.budget:,}/mo)"
                disagreements.append(f"Budget ₹{profile.budget:,} exceeds ₹{req_budget:,}")

        loc_pts = 2
        if req_location and profile.preferred_location:
            loc_ok, ratio = _location_match_score(req_location, profile.preferred_location)
            if loc_ok:
                loc_pts = round(4 * ratio)
                reasons.append(f"Prefers {profile.preferred_location}")
            else:
                loc_pts = 0
                disagreements.append(f"Prefers {profile.preferred_location}")

        score = min(100, max(0, hobby_pts + sleep_pts + study_pts + diet_pts + clean_pts + budget_pts + loc_pts))

        # Check explicit hard filters when user asked for specific attributes
        matches_explicit = True
        if course and course.lower() not in (profile.course or "").lower():
            matches_explicit = False
        if hobbies and not shared_interests:
            matches_explicit = False
        if sleep and sleep_pts == 0:
            matches_explicit = False
        if study and study_pts < 10:
            matches_explicit = False
        if diet and diet_pts == 0:
            matches_explicit = False
        if budget_max and profile.budget > budget_max:
            matches_explicit = False
        if req_pref:
            combined_text = f"{profile.cleanliness} {profile.lifestyle} {profile.diet} {profile.sleep} {profile.study} {profile.hobbies}".lower()
            if req_pref.lower() not in combined_text:
                matches_explicit = False
        if location and profile.preferred_location and not _location_match_score(location, profile.preferred_location)[0]:
            matches_explicit = False

        if not reasons:
            reasons.append(f"{profile.course} student · {profile.sleep} · {profile.diet}")

        item = {
            "id": str(user.id),
            "name": user.name,
            "course": profile.course or user.course or "Student",
            "budget": f"₹{profile.budget:,}/mo" if profile.budget else "Flexible",
            "budgetAmount": profile.budget,
            "match": score,
            "compatibilityScore": score,
            "sleep": profile.sleep or "Flexible",
            "study": profile.study or "Quiet study",
            "diet": profile.diet or "Vegetarian",
            "cleanliness": profile.cleanliness or "Clean",
            "lifestyle": profile.lifestyle or "",
            "preferredLocation": profile.preferred_location or "Campus area",
            "hobbies": cand_hobbies_raw,
            "preferences": [v for v in [profile.cleanliness, profile.sleep, profile.study, profile.diet] if v],
            "sharedInterests": shared_interests,
            "lifestyleCompatibility": f"Sleep: {sleep_status} · Cleanliness: {profile.cleanliness}",
            "studyCompatibility": study_status,
            "budgetCompatibility": budget_status,
            "reasons": reasons,
            "disagreements": disagreements,
            "bio": profile.bio,
            "explanation": "; ".join(reasons[:3]),
            "avatar": "",
        }
        if matches_explicit:
            exact_matches.append(item)
        else:
            near_matches.append(item)

    exact_matches.sort(key=lambda x: (x["compatibilityScore"], len(x["sharedInterests"])), reverse=True)
    near_matches.sort(key=lambda x: (len(x["disagreements"]), -x["compatibilityScore"]))

    return {
        "exactMatchesFound": len(exact_matches) > 0,
        "matches": exact_matches[:limit],
        "alternatives": near_matches[:3] if not exact_matches else [],
        "totalMatches": len(exact_matches),
    }


def search_mess(
    db: Session,
    *,
    location: str | None = None,
    max_budget: float | None = None,
    strict_budget: bool = True,
    diet: str | None = None,
    meal_options: list[str] | None = None,
    max_distance_km: float | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    plans = db.query(MessPlan).filter(MessPlan.is_active).all()
    feedback_rows = db.query(Feedback).filter(Feedback.category == "mess").all()

    exact: list[dict[str, Any]] = []
    alternatives: list[dict[str, Any]] = []

    is_monthly_budget = max_budget is None or max_budget >= 500

    for plan in plans:
        loc_ok, loc_ratio = _location_match_score(location, plan.city, plan.area, plan.location)
        plan_meals = split_pipe_or_comma(plan.meal_options) or [plan.meal]

        cost_to_check = plan.monthly_cost if is_monthly_budget else plan.price
        budget_ok = max_budget is None or cost_to_check <= max_budget

        diet_ok = True
        diet_score = 80.0
        if diet:
            rd = diet.lower()
            pd = (plan.diet_type or "").lower()
            if "veg" in rd and "non" not in rd:
                if pd == "vegetarian":
                    diet_score = 100.0
                else:
                    diet_ok = False
                    diet_score = 45.0 if "veg" in pd else 0.0
            elif "non" in rd:
                if "non" in pd:
                    diet_score = 100.0
                else:
                    diet_ok = False
                    diet_score = 20.0

        meal_ok = True
        if meal_options:
            lower_opts = [m.lower() for m in plan_meals] + [plan.meal.lower()]
            meal_ok = all(any(req.lower() in opt for opt in lower_opts) for req in meal_options)

        dist_ok = max_distance_km is None or plan.distance_km <= max_distance_km

        # Match reviews mentioning this mess name or general mess reviews
        matching_reviews = [
            {"rating": f.rating, "comment": f.comment}
            for f in feedback_rows
            if plan.name.lower() in f.comment.lower()
        ]

        cost_score = 85.0
        if max_budget:
            if cost_to_check <= max_budget:
                cost_score = min(100.0, 75.0 + ((max_budget - cost_to_check) / max(max_budget, 1.0)) * 30.0)
            else:
                cost_score = max(0.0, 50.0 - ((cost_to_check - max_budget) / max(max_budget, 1.0)) * 90.0)
        else:
            cost_score = max(30.0, 100.0 - (plan.monthly_cost / 50.0))

        dist_score = max(20.0, 100.0 - plan.distance_km * 20.0)
        score = round(0.30 * cost_score + 0.25 * (loc_ratio * 100.0) + 0.25 * diet_score + 0.20 * (plan.rating / 5.0 * 60.0 + dist_score * 0.40))

        reasons: list[str] = []
        differences: list[str] = []
        if max_budget is not None:
            if cost_to_check <= max_budget:
                reasons.append(f"₹{int(plan.monthly_cost):,}/mo fits within your ₹{int(max_budget):,} mess budget")
            else:
                differences.append(f"₹{int(cost_to_check - max_budget):,} above ₹{int(max_budget):,} budget")
        else:
            reasons.append(f"₹{int(plan.monthly_cost):,}/mo (₹{int(plan.price)}/plate)")

        if location:
            if loc_ok:
                reasons.append(f"Near {plan.location or plan.area} ({plan.distance_km:.1f} km)")
            else:
                differences.append(f"Located in {plan.location or plan.area}")
        else:
            reasons.append(f"{plan.distance_km:.1f} km away in {plan.location or plan.area}")

        if diet:
            if diet_ok:
                reasons.append(f"Matches {diet} diet ({plan.diet_type})")
            else:
                differences.append(f"Menu type is {plan.diet_type}")

        if not meal_ok and meal_options:
            differences.append(f"Covers {', '.join(plan_meals)}")

        payload = {
            "id": str(plan.id),
            "name": plan.name,
            "meal": plan.meal,
            "menu": plan.menu,
            "time": plan.time,
            "monthlyCost": plan.monthly_cost,
            "perMealPrice": plan.price,
            "location": plan.location or plan.area,
            "area": plan.area,
            "city": plan.city or plan.area,
            "distanceKm": plan.distance_km,
            "mealOptions": plan_meals,
            "dietType": plan.diet_type,
            "rating": plan.rating,
            "reviews": matching_reviews,
            "image": plan.image_url,
            "matchScore": score,
            "whyMatches": reasons,
            "differences": differences,
        }

        if loc_ok and (budget_ok or not strict_budget) and diet_ok and meal_ok and dist_ok:
            exact.append(payload)
        else:
            alternatives.append(payload)

    exact.sort(key=lambda x: (x["matchScore"], x["rating"], -x["monthlyCost"]), reverse=True)
    alternatives.sort(key=lambda x: (len(x["differences"]), -x["matchScore"], x["monthlyCost"]))

    return {
        "exactMatchesFound": len(exact) > 0,
        "messOptions": exact[:limit],
        "alternatives": alternatives[:3] if not exact else [],
        "totalMatches": len(exact),
    }


def calculate_combinations(
    db: Session,
    *,
    max_monthly_cost: float | None = None,
    strict_budget: bool = True,
    location: str | None = None,
    hobbies: list[str] | None = None,
    sleep: str | None = None,
    study: str | None = None,
    diet: str | None = None,
    cleanliness: str | None = None,
    amenities: list[str] | None = None,
    room_type: str | None = None,
    gender: str | None = None,
    priorities: list[str] | None = None,
    current_user_id: int | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    weights = compute_weights(priorities)

    # Retrieve real records from DB
    hostels = db.query(Hostel).options(joinedload(Hostel.rooms)).all()
    mess_plans = db.query(MessPlan).filter(MessPlan.is_active).all()
    roommate_res = search_roommates(
        db,
        current_user_id=current_user_id,
        hobbies=hobbies,
        sleep=sleep,
        study=study,
        diet=diet,
        cleanliness=cleanliness,
        location=location,
        limit=10,
    )
    all_roommates = roommate_res["matches"] or roommate_res["alternatives"]

    if not hostels or not mess_plans or not all_roommates:
        return {
            "combinations": [],
            "alternatives": [],
            "weightsUsed": weights,
            "explanation": "Insufficient rooms, mess plans, or roommate profiles in the database to form a complete living combination.",
        }

    requested_amenities = [a.strip() for a in (amenities or []) if a.strip()]
    within_budget: list[dict[str, Any]] = []
    over_budget: list[dict[str, Any]] = []

    for hostel in hostels:
        loc_ok, loc_ratio = _location_match_score(
            location, hostel.city, hostel.area, hostel.location, hostel.address, hostel.campus_landmark
        )
        # If user specified a strict location and there ARE hostels in that location, skip far-away cities for primary matches
        if location and not loc_ok:
            continue

        if gender and gender.lower() not in {"any", "all"}:
            hp = (hostel.gender_preference or "Any").lower()
            if hp != "any" and hp != gender.lower():
                continue

        h_amenities = split_pipe_or_comma(hostel.amenities)
        if requested_amenities and not all(_amenity_matches(req, h_amenities) for req in requested_amenities):
            continue

        safety_score, safety_features = _compute_safety_score(hostel, h_amenities)

        # Evaluate each distinct available room tier in the hostel
        room_options = sorted(hostel.rooms, key=lambda r: r.monthly_rent) if hostel.rooms else []
        if not room_options:
            room_options = [
                Room(
                    id=0,
                    hostel_id=hostel.id,
                    room_number="101",
                    room_type=hostel.room_type,
                    capacity=hostel.capacity,
                    occupied=hostel.occupied,
                    monthly_rent=hostel.rent,
                    security_deposit=hostel.security_deposit,
                    is_available=hostel.is_available,
                )
            ]

        for room in room_options:
            if not (room.is_available and room.occupied < room.capacity and hostel.is_available):
                continue
            if room_type and not _room_type_matches(room_type, room.room_type):
                continue

            # Find best mess plan compatible with this hostel's city/area & student's diet
            best_mess: tuple[float, MessPlan, float] | None = None
            for mp in mess_plans:
                mp_loc_ok, mp_loc_ratio = _location_match_score(
                    hostel.location or hostel.area, mp.city, mp.area, mp.location
                )
                food_score = 80.0
                if diet:
                    rd = diet.lower()
                    pd = (mp.diet_type or "").lower()
                    if "veg" in rd and "non" not in rd:
                        food_score = 100.0 if pd == "vegetarian" else (60.0 if "veg" in pd else 5.0)
                    elif "non" in rd:
                        food_score = 100.0 if "non" in pd else 15.0
                else:
                    food_score = 90.0 if "veg" in (mp.diet_type or "").lower() else 80.0

                food_score = min(100.0, food_score * 0.75 + (mp.rating / 5.0) * 25.0)
                # Prefer same-city mess strongly
                mess_pair_rank = (100.0 if mp_loc_ok else 0.0) + (mp_loc_ratio * 30.0) + food_score - (mp.monthly_cost / 200.0)
                if priorities and "affordability" in priorities:
                    mess_pair_rank -= mp.monthly_cost / 60.0
                if best_mess is None or mess_pair_rank > best_mess[0]:
                    best_mess = (mess_pair_rank, mp, food_score)

            assert best_mess is not None
            _, chosen_mess, food_score = best_mess

            # Find best roommate compatible with this hostel's location/budget & student's traits
            best_rm: tuple[float, dict[str, Any]] | None = None
            for rm in all_roommates:
                rm_loc_ok, _ = _location_match_score(hostel.city or hostel.area, rm["preferredLocation"])
                rm_budget_diff = abs((rm["budgetAmount"] or room.monthly_rent) - room.monthly_rent)
                rm_budget_bonus = 15.0 if rm_budget_diff <= 1500 else (5.0 if rm_budget_diff <= 3000 else -10.0)
                rm_rank = rm["compatibilityScore"] + (15.0 if rm_loc_ok else 0.0) + rm_budget_bonus
                if best_rm is None or rm_rank > best_rm[0]:
                    best_rm = (rm_rank, rm)

            assert best_rm is not None
            _, chosen_rm = best_rm

            room_cost = round(room.monthly_rent + (hostel.other_charges or 0.0), 2)
            mess_cost = round(chosen_mess.monthly_cost, 2)
            transport_cost = round(hostel.transport_cost if hostel.transport_cost else max(350.0, hostel.distance_km * 450.0), 2)
            essentials_cost = _compute_essentials_cost(h_amenities)
            total_cost = round(room_cost + mess_cost + transport_cost + essentials_cost, 2)
            remaining = round(max_monthly_cost - total_cost, 2) if max_monthly_cost is not None else None

            # Component scores (0-100)
            if max_monthly_cost is not None and max_monthly_cost > 0:
                if total_cost <= max_monthly_cost:
                    headroom_ratio = (max_monthly_cost - total_cost) / max_monthly_cost
                    budget_score = min(100.0, 72.0 + headroom_ratio * 45.0)
                else:
                    over_ratio = (total_cost - max_monthly_cost) / max_monthly_cost
                    budget_score = max(0.0, 50.0 - over_ratio * 100.0)
            else:
                budget_score = max(25.0, min(100.0, 115.0 - (total_cost / 220.0)))

            distance_score = max(20.0, 100.0 - hostel.distance_km * 18.0)
            location_score = (loc_ratio * 65.0) + (distance_score * 0.35)
            room_quality_score = min(100.0, (hostel.rating / 5.0 * 65.0) + (len(h_amenities) * 7.0))
            roommate_score = float(chosen_rm["compatibilityScore"])

            decision_score = round(
                weights["budget_suitability"] * budget_score
                + weights["location"] * location_score
                + weights["room_quality"] * room_quality_score
                + weights["roommate_compatibility"] * roommate_score
                + weights["safety"] * float(safety_score)
                + weights["food_compatibility"] * food_score
            )

            why_selected = [
                f"Total ₹{int(total_cost):,}/mo (Room ₹{int(room_cost):,} + Mess ₹{int(mess_cost):,} + Transport ₹{int(transport_cost):,} + Essentials ₹{int(essentials_cost):,})",
                f"{hostel.distance_km:.1f} km from {hostel.campus_landmark} · Safety {safety_score}/100",
                f"Roommate {chosen_rm['name']} ({chosen_rm['compatibilityScore']}% match: {chosen_rm['explanation']})",
                f"Mess {chosen_mess.name} ({chosen_mess.diet_type}, ₹{int(mess_cost):,}/mo)",
            ]
            if remaining is not None and remaining >= 0:
                why_selected.insert(1, f"Leaves ₹{int(remaining):,}/mo remaining in your ₹{int(max_monthly_cost):,} budget")

            combo = {
                "id": f"combo-{hostel.id}-r{room.id}-m{chosen_mess.id}-u{chosen_rm['id']}",
                "room": {
                    "id": str(hostel.id),
                    "roomId": str(room.id) if room.id else None,
                    "roomNumber": room.room_number,
                    "roomType": room.room_type,
                    "name": f"{hostel.name} ({room.room_type})",
                    "area": hostel.location or hostel.area,
                    "city": hostel.city or hostel.area,
                    "campusLandmark": hostel.campus_landmark or hostel.area,
                    "distanceKm": hostel.distance_km,
                    "rent": room_cost,
                    "amenities": h_amenities,
                    "verified": hostel.verified,
                    "safetyFeatures": safety_features,
                    "image": hostel.image_url,
                },
                "roommate": {
                    "id": chosen_rm["id"],
                    "name": chosen_rm["name"],
                    "match": chosen_rm["compatibilityScore"],
                    "course": chosen_rm["course"],
                    "hobbies": chosen_rm["hobbies"],
                    "diet": chosen_rm["diet"],
                    "sleep": chosen_rm["sleep"],
                    "reasons": chosen_rm["reasons"],
                },
                "mess": {
                    "id": str(chosen_mess.id),
                    "name": chosen_mess.name,
                    "monthlyCost": mess_cost,
                    "dietType": chosen_mess.diet_type,
                    "mealOptions": split_pipe_or_comma(chosen_mess.meal_options),
                    "distanceKm": chosen_mess.distance_km,
                    "status": "Active",
                },
                "monthlyCost": {
                    "room": room_cost,
                    "mess": mess_cost,
                    "transport": transport_cost,
                    "essentials": essentials_cost,
                    "total": total_cost,
                },
                "remainingBudget": remaining,
                "safetyScore": safety_score,
                "foodScore": round(food_score),
                "locationScore": round(location_score),
                "freshness": "Live database calculation",
                "availability": f"{hostel.available_rooms} rooms available",
                "decisionScore": decision_score,
                "scoreBreakdown": {
                    "budget": round(budget_score),
                    "location": round(location_score),
                    "roomQuality": round(room_quality_score),
                    "roommate": round(roommate_score),
                    "safety": safety_score,
                    "food": round(food_score),
                },
                "whySelected": why_selected,
            }

            if max_monthly_cost is not None and strict_budget and total_cost > max_monthly_cost:
                combo["overBudgetBy"] = round(total_cost - max_monthly_cost, 2)
                over_budget.append(combo)
            else:
                within_budget.append(combo)

    # Deduplicate by hostel_id keeping highest-scoring room tier per hostel first unless all options are needed
    def _best_per_hostel(items: list[dict[str, Any]], sort_key) -> list[dict[str, Any]]:
        items.sort(key=sort_key, reverse=True)
        seen_hostels: set[str] = set()
        unique: list[dict[str, Any]] = []
        for item in items:
            hid = item["room"]["id"]
            if hid not in seen_hostels:
                seen_hostels.add(hid)
                unique.append(item)
        return unique

    ranked = _best_per_hostel(within_budget, lambda c: (c["decisionScore"], -c["monthlyCost"]["total"], c["safetyScore"]))
    alternatives = sorted(over_budget, key=lambda c: (c["monthlyCost"]["total"], -c["decisionScore"]))[:3]

    explanation = ""
    if not ranked:
        if alternatives and max_monthly_cost is not None:
            cheapest = alternatives[0]
            explanation = (
                f"No complete living package fits within ₹{int(max_monthly_cost):,}/month"
                + (f" in {location}" if location else "")
                + f". The most affordable real combination is {cheapest['room']['name']} + {cheapest['mess']['name']} at "
                f"₹{int(cheapest['monthlyCost']['total']):,}/month (₹{int(cheapest['overBudgetBy']):,} above budget: "
                f"Room ₹{int(cheapest['monthlyCost']['room']):,}, Mess ₹{int(cheapest['monthlyCost']['mess']):,}, "
                f"Transport ₹{int(cheapest['monthlyCost']['transport']):,}, Essentials ₹{int(cheapest['monthlyCost']['essentials']):,})."
            )
        elif location:
            explanation = f"No verified listings matched all filters in {location}. Try expanding your location or adjusting room/diet filters."
        else:
            explanation = "No matching living combinations found for the selected filters."

    return {
        "combinations": ranked[:limit],
        "alternatives": alternatives if not ranked else [],
        "weightsUsed": weights,
        "explanation": explanation,
    }


def search_products(
    db: Session,
    *,
    query_text: str | None = None,
    max_price: float | None = None,
    location: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    rows = db.query(Product).filter(Product.is_active, Product.stock > 0).all()
    results = []
    q = (query_text or "").strip().lower()
    stop_words = {"find", "buy", "need", "want", "show", "me", "a", "an", "the", "for", "under", "below", "product", "products", "marketplace", "item", "items", "student", "cheap", "affordable", "in"}
    tokens = [t for t in q.split() if len(t) >= 2 and t not in stop_words and not t.isdigit()]

    for prod in rows:
        if max_price is not None and prod.price > max_price:
            continue
        if location and not _location_match_score(location, prod.location)[0]:
            # Still allow Campus Store items if no exact city product matches
            if "campus" not in prod.location.lower():
                continue
        text = f"{prod.title} {prod.description} {prod.category} {prod.condition}".lower()
        if tokens and not any(tok in text for tok in tokens):
            continue
        results.append(
            {
                "id": str(prod.id),
                "title": prod.title,
                "description": prod.description,
                "price": prod.price,
                "stock": prod.stock,
                "condition": prod.condition,
                "category": prod.category,
                "location": prod.location,
                "seller": prod.contact_name,
                "rating": prod.rating,
                "image": prod.image_url,
            }
        )
    results.sort(key=lambda p: (-p["rating"], p["price"]))
    return results[:limit]
