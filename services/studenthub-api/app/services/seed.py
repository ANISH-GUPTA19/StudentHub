from sqlalchemy.orm import Session

from app.core.auth import hash_password
from app.models.entities import (
    Feedback,
    Hostel,
    MessPlan,
    Notification,
    Product,
    ProductCategory,
    ProductImage,
    Room,
    RoomImage,
    RoommateProfile,
    User,
)


DEFAULT_CATEGORIES = [
    ("books", "Books & Notes"),
    ("electronics", "Electronics"),
    ("furniture", "Furniture"),
    ("cycles", "Cycles"),
    ("essentials", "Student Essentials"),
]


def create_notification(db: Session, user_id: int, title: str, message: str, category: str = "system", link: str = "") -> None:
    db.add(Notification(user_id=user_id, title=title[:160], message=message[:500], category=category, link=link))


def ensure_seed_data(db: Session) -> None:
    # 1. Seed hostels if empty
    if db.query(Hostel).count() == 0:
        db.add_all(
            [
                Hostel(
                    name="The Scholar House",
                    area="North Campus",
                    rent=8500,
                    rating=4.8,
                    verified=True,
                    amenities="Wi-Fi|Meals|Study room|Security",
                    image_url="https://images.unsplash.com/photo-1566073771259-6a8506099945?w=900",
                    address="14 Academic Lane, North Campus",
                    location="North Campus",
                    contact_name="Scholar House Warden",
                    contact_phone="+91 98765 41001",
                    security_deposit=8500,
                    other_charges=500,
                    room_type="Double",
                    gender_preference="Any",
                    rules="Quiet hours after 10:30 PM|Visitor sign-in at reception|No smoking inside rooms",
                    capacity=2,
                    occupied=0,
                    total_rooms=6,
                    available_rooms=4,
                    is_available=True,
                    description="Well-lit student residency within walking distance of lecture halls with high-speed Wi-Fi and study lounge.",
                ),
                Hostel(
                    name="Lakeview Residency",
                    area="University Lake",
                    rent=7200,
                    rating=4.6,
                    verified=True,
                    amenities="Wi-Fi|Laundry|Parking|Security",
                    image_url="https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?w=900",
                    address="22 Lakefront Road, University Lake",
                    location="University Lake",
                    contact_name="Lakeview Caretaker",
                    contact_phone="+91 98765 41002",
                    security_deposit=7000,
                    other_charges=300,
                    room_type="Shared",
                    gender_preference="Boys",
                    rules="Main gate closes at 11:00 PM|Laundry slot booking via desk|Keep corridors clean",
                    capacity=2,
                    occupied=0,
                    total_rooms=5,
                    available_rooms=3,
                    is_available=True,
                    description="Peaceful lake-facing PG accommodation with covered cycle parking, laundry facilities, and 24/7 CCTV.",
                ),
                Hostel(
                    name="Apex Student Homes",
                    area="Metro Gate",
                    rent=9100,
                    rating=4.7,
                    verified=True,
                    amenities="Meals|Gym|Study room|Wi-Fi|Security",
                    image_url="https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?w=900",
                    address="8 Station Enclave, Metro Gate",
                    location="Metro Gate",
                    contact_name="Apex Desk",
                    contact_phone="+91 98765 41003",
                    security_deposit=9000,
                    other_charges=600,
                    room_type="Single",
                    gender_preference="Girls",
                    rules="Biometric entry required|Mess timings must be followed|Guests allowed in common lounge only",
                    capacity=1,
                    occupied=0,
                    total_rooms=8,
                    available_rooms=5,
                    is_available=True,
                    description="Modern single-occupancy rooms right beside Metro Gate with gym access, meals, and quiet study zones.",
                ),
            ]
        )
        db.commit()

    # Backfill metadata & rooms for any existing hostels
    hostel_meta = {
        "The Scholar House": {
            "city": "Delhi",
            "campus_landmark": "North Campus",
            "distance_km": 0.6,
            "safety_score": 92,
            "safety_features": "24/7 CCTV|Warden on site|Biometric entry|Visitor log",
            "transport_cost": 450.0,
        },
        "Lakeview Residency": {
            "city": "Delhi",
            "campus_landmark": "University Lake",
            "distance_km": 1.4,
            "safety_score": 88,
            "safety_features": "24/7 CCTV|Gate security|Covered parking",
            "transport_cost": 900.0,
        },
        "Apex Student Homes": {
            "city": "Delhi",
            "campus_landmark": "Metro Gate",
            "distance_km": 0.4,
            "safety_score": 94,
            "safety_features": "Biometric entry|24/7 CCTV|Women safety warden|Emergency desk",
            "transport_cost": 400.0,
        },
    }

    additional_hostels = [
        {
            "name": "Kakadeo Budget Hostel",
            "area": "Kakadeo",
            "location": "Kakadeo, Kanpur",
            "city": "Kanpur",
            "campus_landmark": "Kakadeo Coaching Hub",
            "distance_km": 0.6,
            "rent": 4200.0,
            "rating": 4.4,
            "amenities": "Wi-Fi|Security|RO Water|Study desk",
            "safety_score": 85,
            "safety_features": "24/7 CCTV|Caretaker on site|Gate lock 11 PM",
            "transport_cost": 450.0,
            "room_type": "Triple",
            "gender_preference": "Any",
            "capacity": 3,
            "total_rooms": 8,
            "available_rooms": 5,
            "security_deposit": 4000.0,
            "other_charges": 200.0,
            "image_url": "https://images.unsplash.com/photo-1555854877-bab0e564b8d5?w=900",
            "address": "19 Coaching Hub Lane, Kakadeo, Kanpur",
            "description": "Affordable student hostel in Kakadeo with high-speed Wi-Fi, RO water, and study desks.",
            "rooms": [
                ("101", "Triple", 3, 4200.0),
                ("102", "Double", 2, 5200.0),
            ],
        },
        {
            "name": "Kalyanpur Scholar PG",
            "area": "Kalyanpur",
            "location": "Kalyanpur, Kanpur",
            "city": "Kanpur",
            "campus_landmark": "IIT Kanpur / AITD",
            "distance_km": 0.9,
            "rent": 4800.0,
            "rating": 4.8,
            "amenities": "Wi-Fi|Meals|Laundry|Security|Study room",
            "safety_score": 91,
            "safety_features": "24/7 CCTV|Biometric entry|Warden on site|Power backup",
            "transport_cost": 550.0,
            "room_type": "Double",
            "gender_preference": "Boys",
            "capacity": 2,
            "total_rooms": 8,
            "available_rooms": 4,
            "security_deposit": 4800.0,
            "other_charges": 300.0,
            "image_url": "https://images.unsplash.com/photo-1522771739844-6a9f6d5f14af?w=900",
            "address": "42 GT Road, Kalyanpur, Kanpur",
            "description": "Student PG near IIT Kanpur & AITD shuttle route with fiber Wi-Fi, study lounge, and CCTV security.",
            "rooms": [
                ("101", "Triple", 3, 4800.0),
                ("201", "Double", 2, 6500.0),
                ("301", "Single", 1, 8200.0),
            ],
        },
        {
            "name": "Rawatpur Green Stay",
            "area": "Rawatpur",
            "location": "Rawatpur, Kanpur",
            "city": "Kanpur",
            "campus_landmark": "CSJM / Kanpur Central",
            "distance_km": 2.2,
            "rent": 6400.0,
            "rating": 4.6,
            "amenities": "Wi-Fi|Meals|Laundry|Parking|Security",
            "safety_score": 88,
            "safety_features": "24/7 CCTV|Night guard|Covered parking",
            "transport_cost": 1100.0,
            "room_type": "Double",
            "gender_preference": "Girls",
            "capacity": 2,
            "total_rooms": 6,
            "available_rooms": 3,
            "security_deposit": 6000.0,
            "other_charges": 300.0,
            "image_url": "https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?w=900",
            "address": "11 Station Link Road, Rawatpur, Kanpur",
            "description": "Safe girls PG in Rawatpur with warden supervision, laundry, and quick transit access.",
            "rooms": [
                ("101", "Double", 2, 6400.0),
                ("102", "Single", 1, 7900.0),
            ],
        },
        {
            "name": "Mukherjee Nagar Budget PG",
            "area": "Mukherjee Nagar",
            "location": "Mukherjee Nagar, Delhi",
            "city": "Delhi",
            "campus_landmark": "North Campus",
            "distance_km": 1.8,
            "rent": 4900.0,
            "rating": 4.5,
            "amenities": "Wi-Fi|Study room|Security|RO Water",
            "safety_score": 84,
            "safety_features": "24/7 CCTV|Reception desk",
            "transport_cost": 950.0,
            "room_type": "Triple",
            "gender_preference": "Boys",
            "capacity": 3,
            "total_rooms": 10,
            "available_rooms": 4,
            "security_deposit": 5000.0,
            "other_charges": 250.0,
            "image_url": "https://images.unsplash.com/photo-1595526114035-0d45ed16cfbf?w=900",
            "address": "105 Batra Cinema Road, Mukherjee Nagar, Delhi",
            "description": "Quiet budget rooms near North Campus with dedicated study hall and high-speed Wi-Fi.",
            "rooms": [
                ("101", "Triple", 3, 4900.0),
                ("102", "Double", 2, 6800.0),
                ("201", "Single", 1, 9200.0),
            ],
        },
        {
            "name": "Kamla Nagar Campus Nest",
            "area": "Kamla Nagar",
            "location": "Kamla Nagar, Delhi",
            "city": "Delhi",
            "campus_landmark": "North Campus",
            "distance_km": 0.5,
            "rent": 11500.0,
            "rating": 4.9,
            "amenities": "Wi-Fi|Meals|AC|Laundry|Security|Gym",
            "safety_score": 95,
            "safety_features": "Biometric entry|24/7 CCTV|Security guard|Fire safety",
            "transport_cost": 400.0,
            "room_type": "Double",
            "gender_preference": "Any",
            "capacity": 2,
            "total_rooms": 9,
            "available_rooms": 3,
            "security_deposit": 11500.0,
            "other_charges": 500.0,
            "image_url": "https://images.unsplash.com/photo-1540518614846-7ede433c4574?w=900",
            "address": "27 Bungalow Road, Kamla Nagar, North Campus, Delhi",
            "description": "Premium student housing steps away from North Campus colleges with AC, gym, and biometric access.",
            "rooms": [
                ("101", "Double", 2, 11500.0),
                ("201", "Single", 1, 13800.0),
            ],
        },
        {
            "name": "Aliganj Student Homes",
            "area": "Aliganj",
            "location": "Aliganj, Lucknow",
            "city": "Lucknow",
            "campus_landmark": "Lucknow University",
            "distance_km": 1.4,
            "rent": 4600.0,
            "rating": 4.5,
            "amenities": "Wi-Fi|Meals|Parking|Security",
            "safety_score": 86,
            "safety_features": "24/7 CCTV|Gate security|Visitor log",
            "transport_cost": 750.0,
            "room_type": "Triple",
            "gender_preference": "Any",
            "capacity": 3,
            "total_rooms": 10,
            "available_rooms": 5,
            "security_deposit": 4600.0,
            "other_charges": 250.0,
            "image_url": "https://images.unsplash.com/photo-1566073771259-6a8506099945?w=900",
            "address": "61 Sector H, Aliganj, Lucknow",
            "description": "Budget-friendly student rooms near Lucknow University with study desks, parking, and Wi-Fi.",
            "rooms": [
                ("101", "Triple", 3, 4600.0),
                ("102", "Double", 2, 6200.0),
            ],
        },
        {
            "name": "Sector 62 Tech Campus PG",
            "area": "Sector 62",
            "location": "Sector 62, Noida",
            "city": "Noida",
            "campus_landmark": "Sector 62 Institutional Area",
            "distance_km": 0.7,
            "rent": 9800.0,
            "rating": 4.8,
            "amenities": "Wi-Fi|Meals|Laundry|Gym|Security|Parking",
            "safety_score": 93,
            "safety_features": "Biometric entry|24/7 CCTV|Security guard|Shuttle",
            "transport_cost": 550.0,
            "room_type": "Single",
            "gender_preference": "Any",
            "capacity": 1,
            "total_rooms": 10,
            "available_rooms": 4,
            "security_deposit": 9800.0,
            "other_charges": 500.0,
            "image_url": "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?w=900",
            "address": "B-24 Institutional Area, Sector 62, Noida",
            "description": "Modern single & double student rooms beside Sector 62 tech institutes and metro station.",
            "rooms": [
                ("101", "Double", 2, 8400.0),
                ("201", "Single", 1, 9800.0),
            ],
        },
    ]

    existing_names = {h.name for h in db.query(Hostel).all()}
    for item in additional_hostels:
        if item["name"] in existing_names:
            continue
        row = Hostel(
            name=item["name"],
            area=item["area"],
            location=item["location"],
            city=item["city"],
            campus_landmark=item["campus_landmark"],
            distance_km=item["distance_km"],
            rent=item["rent"],
            rating=item["rating"],
            verified=True,
            amenities=item["amenities"],
            safety_score=item["safety_score"],
            safety_features=item["safety_features"],
            transport_cost=item["transport_cost"],
            room_type=item["room_type"],
            gender_preference=item["gender_preference"],
            capacity=item["capacity"],
            occupied=0,
            total_rooms=item["total_rooms"],
            available_rooms=item["available_rooms"],
            is_available=True,
            security_deposit=item["security_deposit"],
            other_charges=item["other_charges"],
            image_url=item["image_url"],
            address=item["address"],
            contact_name=f"{item['name']} Desk",
            contact_phone="+91 98765 43000",
            rules="Valid student ID required|Quiet hours after 10:30 PM|No smoking",
            description=item["description"],
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        for room_num, r_type, cap, r_rent in item["rooms"]:
            db.add(
                Room(
                    hostel_id=row.id,
                    room_number=room_num,
                    room_type=r_type,
                    capacity=cap,
                    occupied=0,
                    monthly_rent=r_rent,
                    security_deposit=row.security_deposit,
                    is_available=True,
                )
            )
        if row.image_url:
            db.add(RoomImage(hostel_id=row.id, image_url=row.image_url, caption="Main view", sort_order=0))
        db.commit()

    hostels = db.query(Hostel).all()
    for hostel in hostels:
        meta = hostel_meta.get(hostel.name)
        if meta:
            if not hostel.city:
                hostel.city = meta["city"]
            if not hostel.campus_landmark:
                hostel.campus_landmark = meta["campus_landmark"]
            if hostel.distance_km == 1.5:
                hostel.distance_km = meta["distance_km"]
            if hostel.safety_score == 80:
                hostel.safety_score = meta["safety_score"]
            if not hostel.safety_features:
                hostel.safety_features = meta["safety_features"]
            if hostel.transport_cost == 1200.0:
                hostel.transport_cost = meta["transport_cost"]
        if not hostel.city:
            hostel.city = hostel.area
        if not hostel.campus_landmark:
            hostel.campus_landmark = hostel.area
        if not hostel.safety_features:
            hostel.safety_features = "24/7 CCTV|Student ID check"
        if not hostel.location:
            hostel.location = hostel.area
        if not hostel.address:
            hostel.address = f"{hostel.name}, {hostel.area}"
        if not hostel.contact_name:
            hostel.contact_name = f"{hostel.name} Desk"
        if not hostel.contact_phone:
            hostel.contact_phone = "+91 98765 40000"
        if hostel.security_deposit == 0:
            hostel.security_deposit = hostel.rent
        if not hostel.rules:
            hostel.rules = "Valid student ID required|Quiet hours 10:30 PM - 6:00 AM|No smoking"
        if not hostel.description:
            hostel.description = f"Verified student accommodation in {hostel.area} with essential facilities."
        if db.query(Room).filter(Room.hostel_id == hostel.id).count() == 0:
            db.add_all(
                [
                    Room(
                        hostel_id=hostel.id,
                        room_number="101",
                        room_type=hostel.room_type or "Double",
                        capacity=max(1, hostel.capacity or 2),
                        occupied=0,
                        monthly_rent=hostel.rent,
                        security_deposit=hostel.security_deposit,
                        is_available=True,
                    ),
                    Room(
                        hostel_id=hostel.id,
                        room_number="102",
                        room_type="Single",
                        capacity=1,
                        occupied=0,
                        monthly_rent=hostel.rent + 1200,
                        security_deposit=hostel.security_deposit,
                        is_available=True,
                    ),
                ]
            )
        if hostel.image_url and db.query(RoomImage).filter(RoomImage.hostel_id == hostel.id).count() == 0:
            db.add(RoomImage(hostel_id=hostel.id, image_url=hostel.image_url, caption="Main view", sort_order=0))
    db.commit()

    # 2. Seed product categories
    categories_by_slug: dict[str, ProductCategory] = {}
    for slug, name in DEFAULT_CATEGORIES:
        cat = db.query(ProductCategory).filter(ProductCategory.slug == slug).first()
        if not cat:
            cat = ProductCategory(slug=slug, name=name)
            db.add(cat)
            db.commit()
            db.refresh(cat)
        categories_by_slug[slug] = cat

    # 3. Seed default seller & products if products table is empty
    if db.query(Product).count() == 0:
        seller = db.query(User).filter(User.role == "seller").first()
        if not seller:
            seller = User(
                name="Campus Essentials Store",
                email="seller@studenthub.local",
                password_hash=hash_password("SellerPass123!"),
                role="seller",
                phone="+91 98765 42000",
            )
            db.add(seller)
            db.commit()
            db.refresh(seller)

        seed_products = [
            {
                "title": "Dell Inspiron 15",
                "description": "15.6-inch student laptop (16GB RAM, 512GB SSD), lightly used for coursework and coding projects.",
                "price": 38500,
                "stock": 2,
                "condition": "Excellent",
                "category": "electronics",
                "listing_type": "used_senior",
                "location": "North Campus",
                "contact_name": "Riya M.",
                "contact_phone": "+91 98765 42001",
                "image_url": "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?w=900",
                "rating": 4.8,
            },
            {
                "title": "Engineering drawing set",
                "description": "Complete drafter, compass box, scale set, and drawing sheet tube for first-year engineering.",
                "price": 1200,
                "stock": 5,
                "condition": "Like new",
                "category": "books",
                "listing_type": "used_senior",
                "location": "AITD Kanpur",
                "contact_name": "Arjun P.",
                "contact_phone": "+91 98765 42002",
                "image_url": "https://images.unsplash.com/photo-1456324504439-367cee3b3c32?w=900",
                "rating": 4.7,
            },
            {
                "title": "Single bed with mattress",
                "description": "Sturdy wooden single cot with 4-inch orthopedic foam mattress, ideal for hostel or PG rooms.",
                "price": 6800,
                "stock": 3,
                "condition": "Good",
                "category": "furniture",
                "listing_type": "used_senior",
                "location": "University Lake",
                "contact_name": "Sana K.",
                "contact_phone": "+91 98765 42003",
                "image_url": "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?w=900",
                "rating": 4.6,
            },
            {
                "title": "Engineering Mathematics - Latest Edition",
                "description": "Brand new semester reference textbook covering linear algebra, calculus, and differential equations.",
                "price": 950,
                "stock": 14,
                "condition": "Brand new",
                "category": "books",
                "listing_type": "new_seller",
                "location": "Campus Book Store",
                "contact_name": "Campus Book Store",
                "contact_phone": "+91 98765 42004",
                "image_url": "https://images.unsplash.com/photo-1495446815901-a7297e633e8d?w=900",
                "rating": 4.9,
            },
            {
                "title": "Study Desk Lamp",
                "description": "Adjustable LED study lamp with 3 brightness modes and USB charging support for late-night study.",
                "price": 699,
                "stock": 20,
                "condition": "Brand new",
                "category": "essentials",
                "listing_type": "new_seller",
                "location": "Campus Store",
                "contact_name": "Campus Essentials Co.",
                "contact_phone": "+91 98765 42005",
                "image_url": "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?w=900",
                "rating": 4.8,
            },
        ]
        for item in seed_products:
            cat = categories_by_slug.get(item["category"])
            prod = Product(
                seller_id=seller.id,
                category_id=cat.id if cat else None,
                category=item["category"],
                title=item["title"],
                description=item["description"],
                price=item["price"],
                stock=item["stock"],
                condition=item["condition"],
                listing_type=item["listing_type"],
                location=item["location"],
                contact_name=item["contact_name"],
                contact_phone=item["contact_phone"],
                image_url=item["image_url"],
                is_active=True,
                rating=item["rating"],
            )
            db.add(prod)
            db.commit()
            db.refresh(prod)
            if prod.image_url:
                db.add(ProductImage(product_id=prod.id, image_url=prod.image_url, sort_order=0))
                db.commit()

    # 4. Seed mess plans if empty
    if db.query(MessPlan).count() == 0:
        mess_owner = db.query(User).filter(User.role == "mess_owner").first()
        if not mess_owner:
            mess_owner = User(
                name="Campus Dining Network",
                email="messowner@studenthub.local",
                password_hash=hash_password("MessPass123!"),
                role="mess_owner",
                phone="+91 98765 44000",
            )
            db.add(mess_owner)
            db.commit()
            db.refresh(mess_owner)

        seed_mess_plans = [
            {
                "name": "Kakadeo Economy Veg Mess",
                "meal": "Full Day Veg Tiffin",
                "menu": "Aloo paratha, dal tadka, seasonal veg, phulka, steamed rice, curd",
                "time": "7:30 AM – 9:30 PM",
                "price": 70.0,
                "monthly_cost": 2100.0,
                "area": "Kakadeo",
                "location": "Kakadeo, Kanpur",
                "city": "Kanpur",
                "diet_type": "Vegetarian",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.4,
                "rating": 4.5,
                "image_url": "https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=900",
            },
            {
                "name": "Kanpur Annapurna Veg Mess",
                "meal": "Pure Veg Thali",
                "menu": "Poha, rajma chawal, paneer butter masala, roti, green salad",
                "time": "7:30 AM – 9:30 PM",
                "price": 80.0,
                "monthly_cost": 2400.0,
                "area": "Kalyanpur",
                "location": "Kalyanpur, Kanpur",
                "city": "Kanpur",
                "diet_type": "Vegetarian",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.5,
                "rating": 4.8,
                "image_url": "https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=900",
            },
            {
                "name": "IIT Gate Tiffin & Mess",
                "meal": "Homestyle Veg & Non-Veg",
                "menu": "Chole bhature, dal makhani, chicken curry (2x/wk), jeera rice, roti",
                "time": "12:00 PM – 9:45 PM",
                "price": 95.0,
                "monthly_cost": 2900.0,
                "area": "Kalyanpur",
                "location": "Kalyanpur, Kanpur",
                "city": "Kanpur",
                "diet_type": "Veg & Non-Veg",
                "meal_options": "Lunch|Dinner",
                "distance_km": 0.8,
                "rating": 4.6,
                "image_url": "https://images.unsplash.com/photo-1547592180-85f173990554?w=900",
            },
            {
                "name": "North Campus Pure Veg Kitchen",
                "meal": "Pure Veg Student Mess",
                "menu": "Masala dosa, rajma, mix veg, dal fry, jeera rice, raita",
                "time": "7:30 AM – 9:30 PM",
                "price": 85.0,
                "monthly_cost": 2550.0,
                "area": "North Campus",
                "location": "North Campus, Delhi",
                "city": "Delhi",
                "diet_type": "Vegetarian",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.5,
                "rating": 4.8,
                "image_url": "https://images.unsplash.com/photo-1589301760014-d929f3979dbc?w=900",
            },
            {
                "name": "North Campus Mess",
                "meal": "Balanced Combo Plan",
                "menu": "Paneer masala, dal, rice, roti, egg curry option, fresh fruit",
                "time": "7:30 AM – 9:30 PM",
                "price": 95.0,
                "monthly_cost": 2800.0,
                "area": "North Campus",
                "location": "North Campus, Delhi",
                "city": "Delhi",
                "diet_type": "Veg & Non-Veg",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.7,
                "rating": 4.7,
                "image_url": "https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=900",
            },
            {
                "name": "Lakefront Homestyle Dining",
                "meal": "Vegetarian Home Tiffin",
                "menu": "Idli sambar, kadhi chawal, bhindi masala, phulka, salad",
                "time": "8:00 AM – 9:00 PM",
                "price": 80.0,
                "monthly_cost": 2450.0,
                "area": "University Lake",
                "location": "University Lake, Delhi",
                "city": "Delhi",
                "diet_type": "Vegetarian",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.6,
                "rating": 4.6,
                "image_url": "https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=900",
            },
            {
                "name": "Metro Gate Express Meals",
                "meal": "All-Day Non-Veg & Veg Plan",
                "menu": "Omelette/poha, butter chicken, paneer tikka, biryani, roti",
                "time": "7:30 AM – 10:00 PM",
                "price": 110.0,
                "monthly_cost": 3200.0,
                "area": "Metro Gate",
                "location": "Metro Gate, Delhi",
                "city": "Delhi",
                "diet_type": "Non-Vegetarian",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.3,
                "rating": 4.7,
                "image_url": "https://images.unsplash.com/photo-1547592180-85f173990554?w=900",
            },
            {
                "name": "Aliganj Student Tiffin",
                "meal": "Lucknow Veg Mess",
                "menu": "Bedmi poori, arhar dal, aloo gobhi, tawa roti, rice",
                "time": "8:00 AM – 9:30 PM",
                "price": 75.0,
                "monthly_cost": 2250.0,
                "area": "Aliganj",
                "location": "Aliganj, Lucknow",
                "city": "Lucknow",
                "diet_type": "Vegetarian",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.6,
                "rating": 4.6,
                "image_url": "https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=900",
            },
            {
                "name": "Sector 62 Bistro Mess",
                "meal": "Tech Hub Dining Plan",
                "menu": "Upma, dal makhani, chicken/paneer bowl, multi-grain roti, salad",
                "time": "7:30 AM – 10:00 PM",
                "price": 105.0,
                "monthly_cost": 3100.0,
                "area": "Sector 62",
                "location": "Sector 62, Noida",
                "city": "Noida",
                "diet_type": "Veg & Non-Veg",
                "meal_options": "Breakfast|Lunch|Dinner",
                "distance_km": 0.5,
                "rating": 4.7,
                "image_url": "https://images.unsplash.com/photo-1589301760014-d929f3979dbc?w=900",
            },
        ]
        for plan_data in seed_mess_plans:
            db.add(MessPlan(owner_id=mess_owner.id, is_active=True, **plan_data))
        db.commit()

    # 5. Seed student roommate profiles if empty
    if db.query(RoommateProfile).count() == 0:
        seed_roommates = [
            {
                "name": "Aarav Singh",
                "email": "aarav.rm@studenthub.local",
                "course": "Computer Science",
                "budget": 8000,
                "sleep": "Early riser",
                "study": "Quiet study",
                "diet": "Vegetarian",
                "hobbies": "Reading, Chess, Coding",
                "cleanliness": "Very Clean",
                "lifestyle": "Quiet, Non-smoker, Organized",
                "preferred_location": "North Campus, Delhi",
                "bio": "B.Tech CS student who enjoys early mornings, quiet library sessions, and weekend chess.",
            },
            {
                "name": "Kabir Verma",
                "email": "kabir.rm@studenthub.local",
                "course": "Computer Science",
                "budget": 4800,
                "sleep": "Night owl",
                "study": "Quiet study",
                "diet": "Vegetarian",
                "hobbies": "Cricket, Gaming, Coding",
                "cleanliness": "Clean",
                "lifestyle": "Tech-focused, Friendly, Non-smoker",
                "preferred_location": "Kanpur",
                "bio": "Competitive programmer and weekend cricket/FIFA player looking for a chill roommate in Kanpur.",
            },
            {
                "name": "Ananya Gupta",
                "email": "ananya.rm@studenthub.local",
                "course": "Electronics & Communication",
                "budget": 5200,
                "sleep": "Early riser",
                "study": "Quiet study",
                "diet": "Vegetarian",
                "hobbies": "Coding, Reading, Badminton",
                "cleanliness": "Very Clean",
                "lifestyle": "Organized, Calm, Early sleeper",
                "preferred_location": "Kanpur",
                "bio": "Focused engineering student looking for a clean, safe, quiet PG around Kalyanpur or Kakadeo.",
            },
            {
                "name": "Rohan Mishra",
                "email": "rohan.rm@studenthub.local",
                "course": "Mechanical Engineering",
                "budget": 6500,
                "sleep": "Flexible",
                "study": "Group study",
                "diet": "Non-Vegetarian",
                "hobbies": "Cricket, Football, Music",
                "cleanliness": "Moderate",
                "lifestyle": "Social, Sports enthusiast",
                "preferred_location": "Kanpur",
                "bio": "Easygoing mech student who plays campus cricket and prefers collaborative exam prep.",
            },
            {
                "name": "Meera Patel",
                "email": "meera.rm@studenthub.local",
                "course": "Business Analytics",
                "budget": 7800,
                "sleep": "Night owl",
                "study": "Group study",
                "diet": "Vegetarian",
                "hobbies": "Gym, Music, Reading",
                "cleanliness": "Very Clean",
                "lifestyle": "Fitness-oriented, Neat",
                "preferred_location": "North Campus, Delhi",
                "bio": "Analytics student balancing gym routines, music playlists, and late-night case study prep.",
            },
            {
                "name": "Devansh Sharma",
                "email": "devansh.rm@studenthub.local",
                "course": "Information Technology",
                "budget": 9200,
                "sleep": "Night owl",
                "study": "Quiet study",
                "diet": "Non-Vegetarian",
                "hobbies": "Gaming, Coding, Music",
                "cleanliness": "Clean",
                "lifestyle": "Hackathons, Late-night coder",
                "preferred_location": "Sector 62, Noida",
                "bio": "Full-stack builder & PC gamer seeking a like-minded tech roommate near Noida Sector 62.",
            },
            {
                "name": "Sneha Joshi",
                "email": "sneha.rm@studenthub.local",
                "course": "Biotechnology",
                "budget": 5000,
                "sleep": "Early riser",
                "study": "Group study",
                "diet": "Vegetarian",
                "hobbies": "Music, Painting, Reading",
                "cleanliness": "Clean",
                "lifestyle": "Creative, Friendly, Vegetarian",
                "preferred_location": "Aliganj, Lucknow",
                "bio": "Biotech undergrad looking for an affordable, positive shared space near Lucknow University.",
            },
        ]
        for rm in seed_roommates:
            user = db.query(User).filter(User.email == rm["email"]).first()
            if not user:
                user = User(
                    name=rm["name"],
                    email=rm["email"],
                    password_hash=hash_password("StudentPass123!"),
                    role="student",
                    course=rm["course"],
                )
                db.add(user)
                db.commit()
                db.refresh(user)
            db.add(
                RoommateProfile(
                    user_id=user.id,
                    course=rm["course"],
                    budget=rm["budget"],
                    sleep=rm["sleep"],
                    study=rm["study"],
                    diet=rm["diet"],
                    hobbies=rm["hobbies"],
                    cleanliness=rm["cleanliness"],
                    lifestyle=rm["lifestyle"],
                    preferred_location=rm["preferred_location"],
                    bio=rm["bio"],
                )
            )
        db.commit()

    # 6. Seed mess & hostel reviews in feedback if minimal
    if db.query(Feedback).filter(Feedback.category == "mess").count() == 0:
        reviewer = db.query(User).filter(User.role == "student").first()
        if reviewer:
            db.add_all(
                [
                    Feedback(user_id=reviewer.id, category="mess", rating=5, comment="Kanpur Annapurna Veg Mess: Fresh rotis, clean dining hall, and punctual tiffin."),
                    Feedback(user_id=reviewer.id, category="mess", rating=4, comment="North Campus Pure Veg Kitchen: Great south Indian breakfast and hygienic packaging."),
                    Feedback(user_id=reviewer.id, category="mess", rating=5, comment="Kakadeo Economy Veg Mess: Best value under 2500/month with reliable quality."),
                    Feedback(user_id=reviewer.id, category="hostel", rating=5, comment="Kalyanpur Scholar PG: Fast Wi-Fi and supportive warden with CCTV."),
                ]
            )
            db.commit()
