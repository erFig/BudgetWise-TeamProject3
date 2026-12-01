"""Spending categories and rule-based categorization (copied from the M4 repo, plus chat keywords).

Chapter 4's "cost ladder": use the cheapest check first. Most bank descriptions
("STARBUCKS STORE 1234", "UBER *TRIP") can be labeled with a simple keyword rule,
which is free and instant. Only the descriptions no rule matches are sent to the
Categorizer agent (see budgetwise/agents.py), and its answers are cached so the
same merchant never costs a second model call.
"""

import re

# id -> (label shown in the UI, kind)
# kind: "income", "fixed" (bills you must pay), "flexible" (day-to-day choices),
#       "transfer" (money moving between your own accounts, ignored in spending)
CATEGORIES: dict[str, tuple[str, str]] = {
    "income": ("Income", "income"),
    "housing": ("Rent & housing", "fixed"),
    "utilities": ("Utilities & phone", "fixed"),
    "insurance": ("Insurance", "fixed"),
    "debt_payment": ("Loans & cards", "fixed"),
    "education": ("Education", "fixed"),
    "groceries": ("Groceries", "flexible"),
    "dining": ("Dining & coffee", "flexible"),
    "transport": ("Gas & transport", "flexible"),
    "shopping": ("Shopping", "flexible"),
    "entertainment": ("Entertainment", "flexible"),
    "subscriptions": ("Subscriptions", "flexible"),
    "health": ("Health & fitness", "flexible"),
    "personal": ("Personal care", "flexible"),
    "travel": ("Travel", "flexible"),
    "fees": ("Bank fees", "flexible"),
    "transfer": ("Transfers", "transfer"),
    "other": ("Other", "flexible"),
}

CATEGORY_IDS = list(CATEGORIES)
FLEXIBLE = {c for c, (_, kind) in CATEGORIES.items() if kind == "flexible"}
FIXED = {c for c, (_, kind) in CATEGORIES.items() if kind == "fixed"}


def label(category: str) -> str:
    return CATEGORIES.get(category, ("Other", "flexible"))[0]


# Keyword rules, checked in order. Each pattern is matched against the cleaned,
# upper-case description. Order matters: income and transfers first.
RULES: list[tuple[str, str]] = [
    # income
    (r"PAYROLL|DIRECT DEP|DIR DEP|SALARY|PAYCHECK", "income"),
    (
        r"UBER.*(PAYOUT|EARNINGS)|LYFT.*(PAYOUT|EARNINGS)|DOORDASH.*(PAYOUT|DASHER)|INSTACART.*(PAYOUT|SHOPPER)",
        "income",
    ),
    (r"STRIPE TRANSFER|PAYPAL TRANSFER IN|UPWORK|FIVERR", "income"),
    # transfers between own accounts / to savings
    (r"TRANSFER TO SAV|TRANSFER FROM SAV|ONLINE TRANSFER|TO SAVINGS", "transfer"),
    # housing and bills
    (r"\bRENT\b(?! A CAR)|APARTMENT|PROPERTY MGMT|LEASING", "housing"),
    (
        r"FPL|DUKE ENERGY|ELECTRIC|WATER UTIL|UTILITIES|GAS COMPANY|XFINITY|COMCAST|SPECTRUM|AT&T|ATT\b|VERIZON|T-MOBILE|TMOBILE|CRICKET|MINT MOBILE|"
        r"WIRELESS|INTERNET|FIBER|BROADBAND|CABLE BILL|PHONE BILL|WATER BILL|SEWER|TRASH",
        "utilities",
    ),
    (r"GEICO|PROGRESSIVE|STATE FARM|ALLSTATE|INSURANCE|LEMONADE", "insurance"),
    (
        r"STUDENT LOAN|NAVIENT|NELNET|SALLIE MAE|MOHELA|AUTO LOAN|CAR PAYMENT|CAPITAL ONE.*PMT|CREDIT CARD PMT|CARD PAYMENT|DISCOVER.*PMT",
        "debt_payment",
    ),
    (r"TUITION|BOOKSTORE|CHEGG|PEARSON|MCGRAW|FGCU|UNIVERSITY|COLLEGE", "education"),
    # subscriptions (before shopping so "AMAZON PRIME" is a subscription)
    (
        r"NETFLIX|SPOTIFY|HULU|DISNEY\+|DISNEYPLUS|HBO|MAX\.COM|YOUTUBE PREMIUM|APPLE\.COM/BILL|ICLOUD|AMAZON PRIME|PRIME VIDEO|PARAMOUNT|PEACOCK|ADOBE|FIGMA|CANVA|CHATGPT|OPENAI|AUDIBLE|PLAYSTATION|XBOX|NINTENDO",
        "subscriptions",
    ),
    (r"PLANET FITNESS|LA FITNESS|GYM|ORANGETHEORY|CRUNCH", "health"),
    (
        r"AIRLINE|AIRLINES|AIRWAYS|\bAIR\b.*TICKET|FLIGHT|DELTA AIR|SOUTHWEST AIR|JETBLUE|SPIRIT AIR|FRONTIER AIR|"
        r"HOTEL|MOTEL|\bINN\b|MARRIOTT|HILTON|HYATT|AIRBNB|VRBO|EXPEDIA|BOOKING\.COM|HOTELS\.COM|KAYAK|"
        r"\bAMTRAK\b|GREYHOUND|RENTAL CAR|HERTZ|ENTERPRISE RENT|\bAVIS\b|BUDGET RENT",
        "travel",
    ),
    (
        r"OVERDRAFT|NSF FEE|SERVICE FEE|BANK FEE|ATM FEE|LATE FEE|SERVICE CHARGE|INTEREST CHARGE|FINANCE CHARGE|"
        r"FOREIGN TRANSACTION|ANNUAL FEE|PURCHASE INTEREST|CASH ADVANCE FEE|FEE REVERSAL",
        "fees",
    ),
    # day-to-day
    (
        r"PUBLIX|WALMART GROCERY|WAL-MART.*GROC|ALDI|KROGER|TRADER JOE|WHOLE FOODS|WINN-DIXIE|SAFEWAY|COSTCO|SPROUTS|INSTACART(?!.*PAYOUT)|FOOD LION|H-E-B|HEB\b|"
        r"FARMERS MARKET|FARMER'S MARKET|SUPERMARKET|SUPER MARKET|GROCERY|FRESH MARKET",
        "groceries",
    ),
    (
        r"^TST\*|BREW|TAPROOM|KITCHEN|EATERY|BISTRO|DINER|BAKERY|BOBA|STARBUCKS|DUNKIN|CHIPOTLE|MCDONALD|CHICK-FIL-A|CHICK FIL A|TACO BELL|WENDY|BURGER|SUBWAY|PANERA|DOMINO|PIZZA|DOORDASH|UBER \*?EATS|UBEREATS|GRUBHUB|POSTMATES|RESTAURANT|CAFE|COFFEE|GRILL|SUSHI|BAR &|TAVERN|PANDA EXPRESS|WINGSTOP|SWEETGREEN|SHAKE SHACK|FIVE GUYS|CULVER|POPEYES|KFC|ARBY|SONIC DRIVE",
        "dining",
    ),
    (
        r"SHELL|EXXON|MOBIL\b|CHEVRON|SUNOCO|WAWA|RACETRAC|CIRCLE K|SPEEDWAY|BP#|BP \d|MARATHON|7-ELEVEN|CITGO|UBER \*?TRIP|LYFT \*?RIDE|LYFT\b(?!.*PAYOUT)|PARKING|TOLL|SUNPASS|E-ZPASS|TRANSIT|METRO",
        "transport",
    ),
    (
        r"CVS|WALGREENS|PHARMACY|DOCTOR|MEDICAL|DENTAL|CLINIC|HOSPITAL|URGENT CARE",
        "health",
    ),
    (r"GREAT CLIPS|SUPERCUTS|SALON|BARBER|ULTA|SEPHORA", "personal"),
    (
        r"AMAZON|AMZN|TARGET|WALMART|WAL-MART|BEST BUY|SHEIN|TEMU|ETSY|EBAY|NIKE|OLD NAVY|TJ ?MAXX|ROSS|MARSHALLS|HOME DEPOT|LOWE'S|LOWES|IKEA|APPLE STORE|"
        r"BOOK SHOP|BOOKSHOP|BARNES|BOOKS\b",
        "shopping",
    ),
    (
        r"AMC|REGAL|CINEMA|TICKETMASTER|STUBHUB|EVENTBRITE|STEAM|BOWLING|TOPGOLF|CONCERT|DAVE & BUSTER",
        "entertainment",
    ),
    # plain words people type in chat ("$20 on food", "gas", "groceries")
    (r"\bGROCER", "groceries"),
    (
        r"\b(FOOD|LUNCH|DINNER|BREAKFAST|BRUNCH|COFFEE|TAKEOUT|TAKE OUT|DRINKS|SNACKS?|PIZZA|FAST FOOD)\b",
        "dining",
    ),
    (
        r"\b(HOTEL|MOTEL|FLIGHT|FLIGHTS|AIRFARE|PLANE TICKETS?|AIRBNB|HOSTEL|RESORT|TRIP)\b",
        "travel",
    ),
    (r"\b(GAS|FUEL|PARKING|BUS|TRAIN|RIDE|RIDES|TOLLS?)\b", "transport"),
    (r"\b(CLOTHES|SHOES|OUTFIT)\b", "shopping"),
    (r"\b(MOVIES?|CONCERT|GAMES?|BOWLING|TICKETS?)\b", "entertainment"),
    (r"\b(HAIRCUT|NAILS)\b", "personal"),
    (r"\b(MEDICINE|MEDS|DOCTOR|COPAY|PRESCRIPTION)\b", "health"),
]
_COMPILED = [(re.compile(p), c) for p, c in RULES]


def clean_description(raw: str) -> str:
    """Upper-case, collapse spaces, drop long digit runs (card/store numbers)."""
    text = str(raw).upper()
    text = re.sub(r"\b\d{5,}\b", " ", text)  # card fragments, reference numbers
    text = re.sub(r"\s+", " ", text).strip()
    return text


_PREFIXES = re.compile(
    r"^(ZELLE PAYMENT TO|ZELLE PAYMENT FROM|ONLINE PAYMENT|PAYMENT TO|POS DEBIT|POS PURCHASE|DEBIT CARD PURCHASE|"
    r"PURCHASE AUTHORIZED ON \S+|RECURRING PAYMENT|ACH DEBIT|ACH CREDIT|CHECKCARD \S+|SQ \*|SQ\*|TST\* ?|PY \*|PP\*|SP \*)\s*"
)
_ACRONYMS = {
    "FPL",
    "AMC",
    "CVS",
    "ATM",
    "LA",
    "TJ",
    "BP",
    "USA",
    "HBO",
    "AT&T",
    "FGCU",
    "AMZN",
    "KFC",
    "UPS",
}


def merchant_key(raw: str) -> str:
    """A short, stable key for grouping the same merchant ("STARBUCKS STORE 1234 FT MYERS"
    and "STARBUCKS STORE 99" both become "STARBUCKS STORE")."""
    text = clean_description(raw)
    text = _PREFIXES.sub("", text)
    text = re.sub(r"#\s*\S*", " ", text)  # "#1234"
    text = text.replace("*", " ")  # "UBER *EATS" -> "UBER EATS"
    text = re.sub(r"\S*\d\S*", " ", text)  # anything containing digits
    text = re.sub(r"\b(FL|GA|CA|NY|TX|USA|US|INC|LLC|CO|CORP|COM|THE)\b", " ", text)
    words = [w for w in re.split(r"[^A-Z&'+-]+", text) if len(w) > 1]
    return " ".join(words[:3]) or clean_description(raw)[:20]


_NOISE = {
    "DIR",
    "DEP",
    "PPD",
    "ID",
    "PAYMENT",
    "PAYMENTS",
    "PMT",
    "AUTOPAY",
    "BILL",
    "STORE",
    "PENDING",
    "ONLINE",
    "WHSE",
    "SUPERCENTER",
}


def pretty_merchant(raw: str) -> str:
    """Readable merchant name for the UI ("STARBUCKS STORE 1234" -> "Starbucks")."""
    words = [w for w in merchant_key(raw).split() if w not in _NOISE] or merchant_key(
        raw
    ).split()
    return " ".join(w if w in _ACRONYMS else w.capitalize() for w in words)


def rule_category(description: str, amount: float) -> str | None:
    """Category from the keyword rules, or None when no rule matches."""
    text = clean_description(description)
    for pattern, category in _COMPILED:
        if pattern.search(text):
            if category == "income" and amount < 0:
                continue  # e.g. "DOORDASH" spending, not a payout
            if category != "income" and category != "transfer" and amount > 0:
                return "other"  # refunds/credits are not spending
            return category
    if amount > 0:
        return "income" if amount >= 100 else "other"
    return None


# Categories offered as chips when logging by hand (bills included, since people pay them too).
LOG_CATEGORIES = [
    "dining",
    "groceries",
    "transport",
    "shopping",
    "entertainment",
    "personal",
    "health",
    "subscriptions",
    "travel",
    "housing",
    "utilities",
    "education",
    "other",
]

# Plain words people actually typed in testing ("lunch", "snacks", "Publix", "PlayStation").
# Only used to PRE-FILL a form. The user confirms before anything is saved.
KEYWORDS = {
    "dining": [
        "lunch",
        "dinner",
        "breakfast",
        "brunch",
        "food",
        "snack",
        "snacks",
        "coffee",
        "starbucks",
        "restaurant",
        "mcdonalds",
        "mcdonald's",
        "chipotle",
        "pizza",
        "burger",
        "taco",
        "boba",
        "dunkin",
        "wendys",
        "chick-fil-a",
        "chickfila",
        "subway",
        "doordash",
        "ubereats",
        "uber eats",
        "takeout",
        "drinks",
        "bar",
        "fast food",
    ],
    "groceries": [
        "grocery",
        "groceries",
        "publix",
        "aldi",
        "kroger",
        "whole foods",
        "trader joe",
        "costco",
        "sams club",
        "supermarket",
        "winn-dixie",
    ],
    "transport": [
        "gas",
        "fuel",
        "shell",
        "exxon",
        "chevron",
        "wawa",
        "racetrac",
        "uber",
        "lyft",
        "parking",
        "toll",
        "tolls",
        "bus",
        "car wash",
        "oil change",
    ],
    "shopping": [
        "amazon",
        "target",
        "walmart",
        "clothes",
        "shoes",
        "journeys",
        "mall",
        "playstation",
        "ps5",
        "xbox",
        "nintendo",
        "best buy",
        "ikea",
        "shein",
        "nike",
        "gift",
        "gifts",
    ],
    "entertainment": [
        "movie",
        "movies",
        "concert",
        "tickets",
        "game",
        "games",
        "bowling",
        "golf",
        "fun",
        "club",
        "topgolf",
    ],
    "personal": [
        "nails",
        "nail",
        "haircut",
        "hair",
        "barber",
        "salon",
        "makeup",
        "spa",
    ],
    "health": [
        "gym",
        "pharmacy",
        "cvs",
        "walgreens",
        "doctor",
        "medicine",
        "vitamins",
        "copay",
        "dentist",
    ],
    "subscriptions": [
        "netflix",
        "spotify",
        "hulu",
        "disney",
        "subscription",
        "icloud",
        "youtube premium",
        "apple music",
    ],
    "housing": ["rent", "mortgage"],
    "utilities": [
        "phone bill",
        "electric",
        "electricity",
        "water bill",
        "internet",
        "wifi",
    ],
    "education": ["tuition", "textbook", "textbooks", "books for class"],
    "travel": [
        "hotel",
        "motel",
        "flight",
        "flights",
        "airfare",
        "plane ticket",
        "plane tickets",
        "airbnb",
        "hostel",
        "resort",
        "vacation",
        "trip",
    ],
}


# What banks write in their own Category column, mapped to ours. Only used when our own
# merchant rules have nothing better, because banks are often vague ("Shopping" for Topgolf).
BANK_CATEGORIES = {
    "subscriptions": "subscriptions",
    "streaming": "subscriptions",
    "groceries": "groceries",
    "grocery": "groceries",
    "supermarkets": "groceries",
    "dining": "dining",
    "restaurants": "dining",
    "food & drink": "dining",
    "food and drink": "dining",
    "fast food": "dining",
    "coffee shops": "dining",
    "gas": "transport",
    "gas & fuel": "transport",
    "fuel": "transport",
    "transportation": "transport",
    "auto": "transport",
    "automotive": "transport",
    "auto & transport": "transport",
    "parking": "transport",
    "travel": "travel",
    "airfare": "travel",
    "hotel": "travel",
    "lodging": "travel",
    "shopping": "shopping",
    "merchandise": "shopping",
    "home": "shopping",
    "electronics": "shopping",
    "health": "health",
    "health & wellness": "health",
    "medical": "health",
    "pharmacy": "health",
    "fitness": "health",
    "personal": "personal",
    "personal care": "personal",
    "entertainment": "entertainment",
    "recreation": "entertainment",
    "bills & utilities": "utilities",
    "utilities": "utilities",
    "phone": "utilities",
    "education": "education",
    "insurance": "insurance",
    "fees & adjustments": "fees",
    "fees": "fees",
    "interest": "fees",
    "interest expense": "fees",
    "interest charge": "fees",
    "bank fees": "fees",
    "rent": "housing",
    "mortgage": "housing",
    "housing": "housing",
}
# Categories a bank uses for money moving, not spending.
BANK_MOVING_MONEY = {
    "transfer",
    "transfers",
    "payment",
    "payments",
    "payment/credit",
    "credit card payment",
    "payments and credits",
    "income",
    "paycheck",
    "deposit",
}


def bank_category(name: str | None) -> str | None:
    """Our category for a bank's own label, or None if it isn't one we know."""
    return BANK_CATEGORIES.get((name or "").strip().lower())
