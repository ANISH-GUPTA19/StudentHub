import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import create_token, hash_password, optional_user, require_user, verify_password
from app.core.config import get_upload_dir, load_config
from app.core.database import get_db
from app.models.entities import (
    BookingRequest,
    Expense,
    Feedback,
    Hostel,
    MessPlan,
    OrderItem,
    Payment,
    Product,
    ProductCategory,
    ProductImage,
    RoomBooking,
    RoommateGroup,
    RoommateProfile,
    SupportRequest,
    User,
)
from app.schemas.contracts import (
    AIChatRequest,
    BookingRequestCreate,
    BookingStatusUpdate,
    ExpenseRequest,
    FeedbackRequest,
    LoginRequest,
    MarketplaceListingCreateRequest,
    MessPlanCreateRequest,
    PaymentRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ReportRequest,
    RoommateGroupRequest,
    RoommateProfileRequest,
    SupportRequestCreate,
    UploadRequest,
)
from app.services.ai_engine import run_ai_chat
from app.services.providers import BlobStorageProvider, OpenAIProvider
from app.services.recommendation_engine import (
    calculate_combinations,
    search_mess,
    search_roommates,
    split_pipe_or_comma,
)

router = APIRouter(prefix="/api")


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_url = load_config().database_url
        db_mode = "connected (ephemeral sqlite)" if db_url.startswith("sqlite") else "connected"
        return {"status": "healthy", "database": db_mode, "storage": "configured"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@router.post("/auth/register", status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    if body.role not in {"student", "hostel_owner", "mess_owner", "seller"}:
        raise HTTPException(status_code=403, detail="Admin accounts must be provisioned separately")
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account already exists for this email")
    user = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_token(str(user.id), user.role)
    return {
        "user": {"id": str(user.id), "name": user.name, "email": user.email, "role": user.role, "phone": user.phone, "course": user.course},
        "session": {"token": token},
    }


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_token(str(user.id), user.role)
    return {
        "user": {"id": str(user.id), "name": user.name, "email": user.email, "role": user.role, "phone": user.phone, "course": user.course},
        "session": {"token": token},
    }


@router.get("/auth/me")
def current_user(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    user = db.get(User, int(_user["sub"]))
    if not user:
        raise HTTPException(status_code=401, detail="Account not found")
    return {"user": {"id": str(user.id), "name": user.name, "email": user.email, "role": user.role, "phone": user.phone, "course": user.course}}


@router.put("/auth/me")
def update_current_user(body: ProfileUpdateRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    user = db.get(User, int(_user["sub"]))
    if not user:
        raise HTTPException(status_code=401, detail="Account not found")
    user.name = body.name.strip()
    user.phone = body.phone.strip()
    user.course = body.course.strip()
    db.commit()
    db.refresh(user)
    return {"user": {"id": str(user.id), "name": user.name, "email": user.email, "role": user.role, "phone": user.phone, "course": user.course}}


@router.get("/hostels/compare")
def compare_hostels(ids: str, db: Session = Depends(get_db)):
    selected_ids = [int(value) for value in ids.split(",") if value.isdigit()]
    rows = db.query(Hostel).filter(Hostel.id.in_(selected_ids)).all()
    comparisons = []
    for row in rows:
        amenities = [item.strip() for item in (row.amenities or "").split("|") if item.strip()]
        safety_features = [item.strip() for item in (row.safety_features or "").split("|") if item.strip()]
        safety_score = row.safety_score if row.safety_score else min(100, round(row.rating * 18 + (12 if "Security" in amenities else 0)))
        value_score = min(100, round((len(amenities) * 12) + max(0, 100 - (row.rent / 100))))
        comparisons.append(
            {
                "id": str(row.id),
                "name": row.name,
                "area": row.area,
                "rent": row.rent,
                "rating": row.rating,
                "distanceKm": row.distance_km,
                "amenities": amenities,
                "safetyScore": safety_score,
                "safetyFeatures": safety_features,
                "valueScore": value_score,
                "image": row.image_url,
            }
        )
    cheapest = min(comparisons, key=lambda item: item["rent"])["id"] if comparisons else None
    safest = max(comparisons, key=lambda item: item["safetyScore"])["id"] if comparisons else None
    return {"rooms": comparisons, "recommendation": {"cheapest": cheapest, "safest": safest}}


@router.post("/uploads/image")
async def upload_image(file: UploadFile = File(...), _user: dict = Depends(require_user)):
    if _user["role"] not in {"hostel_owner", "mess_owner", "seller", "admin"}:
        raise HTTPException(status_code=403, detail="Only service owners can upload listing images")
    allowed_types = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, WebP, and GIF images are allowed")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image size exceeds the 5 MB limit")
    upload_dir = get_upload_dir()
    os.makedirs(upload_dir, exist_ok=True)
    extension = os.path.splitext(file.filename or "image")[1].lower()
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
    if extension not in allowed_extensions:
        raise HTTPException(status_code=400, detail="Image file extension is not allowed")
    filename = f"{uuid.uuid4().hex}{extension}"
    destination = os.path.join(upload_dir, filename)
    with open(destination, "wb") as output:
        output.write(content)
    return {"objectUrl": f"/uploads/{filename}"}


@router.get("/decision/combinations")
def combination_recommendations(
    max_monthly_cost: float | None = None,
    strict_budget: bool = True,
    location: str | None = None,
    hobbies: str | None = None,
    sleep: str | None = None,
    study: str | None = None,
    diet: str | None = None,
    cleanliness: str | None = None,
    amenities: str | None = None,
    room_type: str | None = None,
    gender: str | None = None,
    priority: str | None = None,
    _user: dict | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    config = load_config()
    ai_provider = OpenAIProvider(
        endpoint=config.azure_openai_endpoint,
        api_key=config.azure_openai_api_key,
        deployment=config.azure_openai_deployment,
        openai_api_key=config.openai_api_key,
        openai_model=config.openai_model,
    )
    result = calculate_combinations(
        db,
        max_monthly_cost=max_monthly_cost,
        strict_budget=strict_budget,
        location=location,
        hobbies=split_pipe_or_comma(hobbies) if hobbies else None,
        sleep=sleep,
        study=study,
        diet=diet,
        cleanliness=cleanliness,
        amenities=split_pipe_or_comma(amenities) if amenities else None,
        room_type=room_type,
        gender=gender,
        priorities=split_pipe_or_comma(priority) if priority else None,
        current_user_id=int(_user["sub"]) if _user else None,
    )
    return {
        "combinations": result["combinations"],
        "alternatives": result["alternatives"],
        "weightsUsed": result["weightsUsed"],
        "explanation": result["explanation"],
        "status": {
            "collegeVerification": "Live in MVP",
            "payments": "Razorpay gateway",
            "ai": ai_provider.mode_label,
        },
    }


@router.get("/roommates/matches")
async def roommates(
    course: str | None = None,
    budget_max: int | None = None,
    preference: str | None = None,
    sleep: str | None = None,
    study: str | None = None,
    diet: str | None = None,
    hobby: str | None = None,
    cleanliness: str | None = None,
    location: str | None = None,
    _user: dict = Depends(require_user),
    db: Session = Depends(get_db),
):
    config = load_config()
    ai = OpenAIProvider(
        endpoint=config.azure_openai_endpoint,
        api_key=config.azure_openai_api_key,
        deployment=config.azure_openai_deployment,
        openai_api_key=config.openai_api_key,
        openai_model=config.openai_model,
    )
    res = search_roommates(
        db,
        current_user_id=int(_user["sub"]),
        hobbies=split_pipe_or_comma(hobby) if hobby else None,
        sleep=sleep,
        study=study,
        diet=diet,
        cleanliness=cleanliness,
        budget_max=budget_max,
        location=location,
        course=course,
        preference=preference,
        limit=20,
    )
    enriched = []
    for item in res["matches"]:
        item_copy = dict(item)
        item_copy["explanation"] = await ai.explain_match(
            item["name"],
            shared_interests=item["sharedInterests"],
            reasons=item["reasons"],
            compatibility=item["compatibilityScore"],
        )
        enriched.append(item_copy)
    return {"matches": enriched, "alternatives": res["alternatives"]}


@router.put("/roommate-profile")
def save_roommate_profile(body: RoommateProfileRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    user_id = int(_user["sub"])
    profile = db.query(RoommateProfile).filter(RoommateProfile.user_id == user_id).first()
    if not profile:
        profile = RoommateProfile(user_id=user_id)
        db.add(profile)
    profile.course = body.course
    profile.budget = body.budget
    profile.sleep = body.sleep
    profile.study = body.study
    profile.diet = body.diet
    profile.hobbies = body.hobbies
    profile.cleanliness = body.cleanliness
    profile.lifestyle = body.lifestyle
    profile.preferred_location = body.preferredLocation
    profile.bio = body.bio
    db.commit()
    db.refresh(profile)
    return {
        "profile": {
            "course": profile.course,
            "budget": profile.budget,
            "sleep": profile.sleep,
            "study": profile.study,
            "diet": profile.diet,
            "hobbies": profile.hobbies,
            "cleanliness": profile.cleanliness,
            "lifestyle": profile.lifestyle,
            "preferredLocation": profile.preferred_location,
            "bio": profile.bio,
        }
    }


@router.get("/roommate-profile")
def get_roommate_profile(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    profile = db.query(RoommateProfile).filter(RoommateProfile.user_id == int(_user["sub"])).first()
    if not profile:
        return {
            "profile": {
                "course": "",
                "budget": 0,
                "sleep": "",
                "study": "",
                "diet": "",
                "hobbies": "",
                "cleanliness": "Clean",
                "lifestyle": "",
                "preferredLocation": "",
                "bio": "",
            }
        }
    return {
        "profile": {
            "course": profile.course,
            "budget": profile.budget,
            "sleep": profile.sleep,
            "study": profile.study,
            "diet": profile.diet,
            "hobbies": profile.hobbies,
            "cleanliness": profile.cleanliness,
            "lifestyle": profile.lifestyle,
            "preferredLocation": profile.preferred_location,
            "bio": profile.bio,
        }
    }


@router.get("/roommate-candidates")
def roommate_candidates(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    res = search_roommates(db, current_user_id=int(_user["sub"]), limit=20)
    candidates = [
        {
            "id": item["id"],
            "name": item["name"],
            "email": "",
            "course": item["course"],
            "budget": item["budgetAmount"],
            "sleep": item["sleep"],
            "study": item["study"],
            "diet": item["diet"],
            "cleanliness": item["cleanliness"],
            "preferredLocation": item["preferredLocation"],
            "hobbies": item["hobbies"],
            "compatibility": item["compatibilityScore"],
            "sharedInterests": item["sharedInterests"],
            "reasons": item["reasons"],
            "disagreements": item["disagreements"],
        }
        for item in res["matches"]
    ]
    return {"candidates": candidates}


@router.post("/roommate-groups", status_code=201)
def create_roommate_group(body: RoommateGroupRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    owner_id = int(_user["sub"])
    member_ids = sorted(set([owner_id, *body.memberIds]))
    group = RoommateGroup(owner_user_id=owner_id, name=body.name, area=body.area, budget=body.budget, member_ids=",".join(str(value) for value in member_ids))
    db.add(group)
    db.commit()
    db.refresh(group)
    return roommate_group_result(group, db)


@router.get("/roommate-groups")
def list_roommate_groups(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    user_id = int(_user["sub"])
    groups = db.query(RoommateGroup).all()
    visible = [group for group in groups if str(user_id) in group.member_ids.split(",")]
    return {"groups": [roommate_group_result(group, db) for group in visible]}


def roommate_group_result(group: RoommateGroup, db: Session) -> dict:
    ids = [int(value) for value in group.member_ids.split(",") if value]
    members = db.query(User).filter(User.id.in_(ids)).all()
    members_by_id = {user.id: user for user in members}
    result_members = [{"id": str(user_id), "name": members_by_id[user_id].name if user_id in members_by_id else "Unknown student"} for user_id in ids]
    return {"id": str(group.id), "name": group.name, "area": group.area, "budget": group.budget, "members": result_members}


@router.get("/mess/menu")
def mess_menu(db: Session = Depends(get_db)):
    owner_plans = db.query(MessPlan).filter(MessPlan.is_active).order_by(MessPlan.id.asc()).all()
    menu = [
        {
            "id": str(plan.id),
            "name": plan.name,
            "meal": plan.meal,
            "menu": plan.menu,
            "time": plan.time,
            "state": "Serving" if idx == 1 else "Available",
            "price": plan.price,
            "monthlyCost": plan.monthly_cost,
            "dietType": plan.diet_type,
            "location": plan.location or plan.area,
            "area": plan.area,
            "distanceKm": plan.distance_km,
            "mealOptions": split_pipe_or_comma(plan.meal_options),
            "rating": plan.rating,
            "image": plan.image_url,
        }
        for idx, plan in enumerate(owner_plans)
    ]
    return {"menu": menu, "subscriptions": [{"mess": menu[0]["name"] if menu else "Campus Mess", "plan": "Monthly", "state": "Approved"}]}


@router.get("/mess/search")
def mess_search(
    location: str | None = None,
    max_cost: float | None = None,
    diet: str | None = None,
    meal: str | None = None,
    max_distance_km: float | None = None,
    db: Session = Depends(get_db),
):
    return search_mess(
        db,
        location=location,
        max_budget=max_cost,
        diet=diet,
        meal_options=split_pipe_or_comma(meal) if meal else None,
        max_distance_km=max_distance_km,
        limit=20,
    )


@router.post("/mess/plans", status_code=201)
def create_mess_plan(body: MessPlanCreateRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    if _user["role"] not in {"mess_owner", "admin"}:
        raise HTTPException(status_code=403, detail="Only mess owners can publish meal plans")
    plan = MessPlan(
        owner_id=int(_user["sub"]),
        name=body.name.strip(),
        meal=body.meal.strip(),
        menu=body.menu.strip(),
        time=body.time.strip(),
        price=body.price,
        image_url=body.imageUrl,
        area=body.area.strip(),
        location=(body.location or body.area).strip(),
        city=(body.city or body.area).strip(),
        diet_type=body.dietType.strip(),
        monthly_cost=body.monthlyCost or round(body.price * 30, 2),
        meal_options="|".join(m.strip() for m in body.mealOptions if m.strip()),
        distance_km=body.distanceKm,
        is_active=True,
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return {
        "plan": {
            "id": str(plan.id),
            "name": plan.name,
            "meal": plan.meal,
            "menu": plan.menu,
            "time": plan.time,
            "price": plan.price,
            "monthlyCost": plan.monthly_cost,
            "dietType": plan.diet_type,
            "location": plan.location,
            "image": plan.image_url,
        }
    }


@router.post("/marketplace/listings", status_code=201)
def create_marketplace_listing(body: MarketplaceListingCreateRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    if _user["role"] not in {"seller", "admin"}:
        raise HTTPException(status_code=403, detail="Only sellers can publish marketplace listings")
    slug = body.category.strip().lower()
    cat = db.query(ProductCategory).filter(ProductCategory.slug == slug).first()
    product = Product(
        seller_id=int(_user["sub"]),
        category_id=cat.id if cat else None,
        category=slug,
        title=body.title.strip(),
        description=f"{body.condition} item listed by {body.contactName}",
        price=round(body.price, 2),
        stock=1,
        condition=body.condition,
        listing_type="new_seller",
        location="Campus Store",
        contact_name=body.contactName.strip(),
        contact_phone=body.contactPhone.strip(),
        image_url=body.imageUrl,
        is_active=True,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    if product.image_url:
        db.add(ProductImage(product_id=product.id, image_url=product.image_url, sort_order=0))
        db.commit()
    return {
        "listing": {
            "id": str(product.id),
            "title": product.title,
            "seller": product.contact_name,
            "contactName": product.contact_name,
            "contactPhone": product.contact_phone,
            "price": product.price,
            "condition": product.condition,
            "rating": product.rating,
            "listingType": product.listing_type,
            "category": product.category,
            "stock": product.stock,
            "image": product.image_url,
        }
    }


@router.get("/marketplace/listings")
def marketplace_listings(db: Session = Depends(get_db)):
    rows = db.query(Product).filter(Product.is_active == True).order_by(Product.id.desc()).all()
    listings = [
        {
            "id": str(row.id),
            "title": row.title,
            "description": row.description,
            "seller": row.contact_name,
            "contactName": row.contact_name,
            "contactPhone": row.contact_phone,
            "price": row.price,
            "stock": row.stock,
            "condition": row.condition,
            "rating": row.rating,
            "listingType": row.listing_type,
            "category": row.category,
            "location": row.location,
            "image": row.image_url,
        }
        for row in rows
    ]
    return {"listings": listings, "pagination": {"page": 1, "pageSize": 50, "total": len(listings)}}


@router.post("/booking-requests", status_code=201)
def create_booking_request(body: BookingRequestCreate, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    if _user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can submit purchase or booking requests")
    owner_id = 0
    if body.targetType == "room":
        row = db.get(Hostel, int(body.targetId)) if body.targetId.isdigit() else None
        owner_id = row.owner_id if row and row.owner_id else int(_user["sub"])
    elif body.targetType == "listing":
        prod = db.get(Product, int(body.targetId)) if body.targetId.isdigit() else None
        owner_id = prod.seller_id if prod else int(_user["sub"])
    elif body.targetType == "mess":
        row = db.get(MessPlan, int(body.targetId)) if body.targetId.isdigit() else None
        owner_id = row.owner_id if row else int(_user["sub"])
    request = BookingRequest(student_id=int(_user["sub"]), owner_id=owner_id, target_type=body.targetType, target_id=body.targetId, target_name=body.targetName, move_in=body.moveIn, duration=body.duration, message=body.message, status="pending")
    db.add(request)
    db.commit()
    db.refresh(request)
    return {"request": {"id": str(request.id), "targetName": request.target_name, "status": request.status}}


@router.get("/owner/dashboard")
def owner_dashboard(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    role = _user["role"]
    owner_id = int(_user["sub"])
    if role not in {"hostel_owner", "mess_owner", "seller", "admin"}:
        raise HTTPException(status_code=403, detail="Owner dashboard access is required")

    requests = db.query(BookingRequest).filter(BookingRequest.owner_id == owner_id).order_by(BookingRequest.id.desc()).all()
    room_listings = db.query(Hostel).filter(Hostel.owner_id == owner_id).all() if role in {"hostel_owner", "admin"} else []
    mess_listings = db.query(MessPlan).filter(MessPlan.owner_id == owner_id).all() if role in {"mess_owner", "admin"} else []
    market_listings = (
        (db.query(Product).all() if role == "admin" else db.query(Product).filter(Product.seller_id == owner_id).all())
        if role in {"seller", "admin"}
        else []
    )
    room_bookings = (
        (db.query(RoomBooking).order_by(RoomBooking.id.desc()).all() if role == "admin" else db.query(RoomBooking).filter(RoomBooking.owner_id == owner_id).order_by(RoomBooking.id.desc()).all())
        if role in {"hostel_owner", "admin"}
        else []
    )
    order_items = (
        (db.query(OrderItem).order_by(OrderItem.id.desc()).all() if role == "admin" else db.query(OrderItem).filter(OrderItem.seller_id == owner_id).order_by(OrderItem.id.desc()).all())
        if role in {"seller", "admin"}
        else []
    )

    payments = []
    for booking in room_bookings:
        payments.append(
            {
                "purpose": f"{booking.booking_code} · {booking.hostel.name if booking.hostel else 'Room'}",
                "amount": booking.total_amount,
                "status": "completed" if booking.status == "Paid" else "pending",
            }
        )
    for item in order_items:
        order = item.order
        if order:
            payments.append(
                {
                    "purpose": f"{order.order_number} · {item.product_title} (x{item.quantity})",
                    "amount": item.line_total,
                    "status": "completed" if order.payment_status == "paid" else "pending",
                }
            )
    for req in requests:
        if req.target_type == "mess":
            listing = db.get(MessPlan, int(req.target_id)) if req.target_id.isdigit() else None
            amount = listing.price if listing else 2800
            payments.append({"purpose": req.target_name, "amount": amount, "status": "completed" if req.status == "approved" else "pending"})

    return {
        "role": role,
        "requests": [{"id": str(row.id), "studentId": str(row.student_id), "targetType": row.target_type, "targetName": row.target_name, "moveIn": row.move_in, "duration": row.duration, "message": row.message, "status": row.status.title()} for row in requests],
        "payments": payments,
        "roomListings": [{"id": str(row.id), "title": row.name, "area": row.area, "price": row.rent, "availableRooms": row.available_rooms, "totalRooms": row.total_rooms} for row in room_listings],
        "messListings": [{"id": str(row.id), "title": row.name, "meal": row.meal, "price": row.price} for row in mess_listings],
        "marketListings": [{"id": str(row.id), "title": row.title, "price": row.price, "stock": row.stock, "isActive": row.is_active} for row in market_listings],
    }


@router.patch("/owner/requests/{request_id}")
def update_owner_request(request_id: int, body: BookingStatusUpdate, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    if _user["role"] not in {"hostel_owner", "mess_owner", "seller", "admin"}:
        raise HTTPException(status_code=403, detail="Owner access is required")
    request = db.get(BookingRequest, request_id)
    if not request or (request.owner_id != int(_user["sub"]) and _user["role"] != "admin"):
        raise HTTPException(status_code=404, detail="Request not found")
    request.status = body.status
    db.add(request)
    db.commit()
    return {"request": {"id": str(request.id), "status": request.status.title()}}


@router.post("/uploads/presign")
async def presign(body: UploadRequest, _user: dict = Depends(require_user)):
    if _user["role"] not in {"hostel_owner", "mess_owner", "seller", "admin"}:
        raise HTTPException(status_code=403, detail="Only service owners can request listing uploads")
    config = load_config()
    return await BlobStorageProvider(config.storage_connection_string).create_presigned_upload(body.type, body.filename, body.contentType)


@router.get("/conversations")
def conversations(_user: dict = Depends(require_user)):
    return {
        "conversations": [
            {"id": "c1", "contact": "Scholar House", "subject": "Room inspection", "lastMessage": "The 4 PM slot is confirmed.", "state": "Unread"},
            {"id": "c2", "contact": "North Campus Mess", "subject": "November plan", "lastMessage": "Your renewal is approved.", "state": "Read"},
            {"id": "c3", "contact": "Student Support", "subject": "Document review", "lastMessage": "Please upload the revised ID proof.", "state": "Open"},
        ]
    }


@router.post("/feedback", status_code=201)
def submit_feedback(body: FeedbackRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    if _user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can submit reviews")
    item = Feedback(user_id=int(_user["sub"]), category=body.category, rating=body.rating, comment=body.comment)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"feedback": {"id": str(item.id), "rating": item.rating, "category": item.category}}


@router.get("/feedback")
def feedback_history(category: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Feedback)
    if category:
        query = query.filter(Feedback.category == category)
    rows = query.order_by(Feedback.id.desc()).all()
    return {"feedback": [{"id": str(row.id), "rating": row.rating, "category": row.category, "comment": row.comment} for row in rows]}


@router.get("/expenses")
def expense_history(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    rows = db.query(Expense).filter(Expense.user_id == int(_user["sub"])).order_by(Expense.id.desc()).all()
    return {"expenses": [{"id": str(row.id), "title": row.title, "amount": row.amount, "category": row.category} for row in rows]}


@router.post("/expenses", status_code=201)
def add_expense(body: ExpenseRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    item = Expense(user_id=int(_user["sub"]), title=body.title, amount=body.amount, category=body.category)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"expense": {"id": str(item.id), "title": item.title, "amount": item.amount, "category": item.category}}


@router.get("/support")
def support_history(_user: dict = Depends(require_user), db: Session = Depends(get_db)):
    rows = db.query(SupportRequest).filter(SupportRequest.user_id == int(_user["sub"])).order_by(SupportRequest.id.desc()).all()
    return {"requests": [{"id": str(row.id), "subject": row.subject, "description": row.description, "status": row.status} for row in rows]}


@router.post("/support", status_code=201)
def add_support_request(body: SupportRequestCreate, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    item = SupportRequest(user_id=int(_user["sub"]), subject=body.subject, description=body.description, status="open")
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"request": {"id": str(item.id), "subject": item.subject, "status": item.status}}


@router.post("/payments/checkout", status_code=201)
def checkout(body: PaymentRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    if _user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can make purchases")
    if body.method == "upi":
        config = load_config()
        merchant_vpa = body.recipientVpa or config.upi_merchant_vpa
        payment = Payment(user_id=int(_user["sub"]), purpose=body.purpose, amount=body.amount, method=body.method, status="pending", gateway="upi")
        db.add(payment)
        db.commit()
        db.refresh(payment)
        response = {"id": str(payment.id), "purpose": payment.purpose, "amount": payment.amount, "method": payment.method, "status": payment.status}
        if not merchant_vpa:
            response["upiError"] = "UPI merchant VPA is not configured"
        else:
            import urllib.parse

            merchant_name = body.recipientName or config.upi_merchant_name
            params = urllib.parse.urlencode({"pa": merchant_vpa, "pn": merchant_name, "am": f"{body.amount:.2f}", "cu": "INR", "tn": f"{body.purpose}-{payment.id}"})
            response["upiIntent"] = f"upi://pay?{params}"
            response["upiQrData"] = response["upiIntent"]
        return {"payment": response}
    # For card/cash without gateway: record as pending unless verified via gateway
    payment = Payment(user_id=int(_user["sub"]), purpose=body.purpose, amount=body.amount, method=body.method, status="pending", gateway="manual")
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return {"payment": {"id": str(payment.id), "purpose": payment.purpose, "amount": payment.amount, "method": payment.method, "status": payment.status}}


@router.post("/ai/chat")
async def ai_chat(body: AIChatRequest, _user: dict = Depends(require_user), db: Session = Depends(get_db)):
    return await run_ai_chat(
        db,
        user_id=int(_user["sub"]),
        message=body.message,
        conversation_id=body.conversationId,
        reset=body.reset,
        active_location=body.activeLocation,
    )


@router.post("/reports", status_code=201)
def reports(body: ReportRequest, _user: dict = Depends(require_user)):
    return {"report": {"id": "rpt-1", "targetType": body.targetType, "targetId": body.targetId, "reason": body.reason, "state": "Open"}}
