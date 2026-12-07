"""The fixed facts of the toy chain: its stores, its item catalogue and its calendar.

Everything here is made up. The shapes copy real problems: two POS systems with their own
store and item codes, a back office with plant codes, a night store whose bills cross midnight.
"""
import datetime as dt
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
UTC = dt.timezone.utc

START = dt.date(2026, 2, 1)          # first trading day the world simulates
END = dt.date(2026, 4, 30)           # last trading day (crosses the 1 April financial-year start)
POS_B_START = dt.date(2026, 3, 1)    # the South chain is bought on this day and brings its own POS
OPENING_COUNT = dt.date(2026, 1, 31)  # stock count before the first trading day

POS_A_KEY = "toy-pos-key-2026"       # the API key the shop POS expects (lesson A01 puts it in .env)


class Store:
    def __init__(self, short_code, name, plant_code, region, pos, pos_ref, opens, closes, opened_on, size):
        self.short_code, self.name, self.plant_code, self.region = short_code, name, plant_code, region
        self.pos, self.pos_ref = pos, pos_ref          # pos: "pos_a" (pulled API) or "pos_b" (webhook push)
        self.opens, self.closes = opens, closes        # minutes after midnight IST; closes may pass 24:00
        self.opened_on, self.size = opened_on, size


STORES = [
    Store("KAR", "Karama", "1001", "North", "pos_a", "S01", 9 * 60, 22 * 60 + 30, START, 1.0),
    Store("BEL", "Bela", "1002", "North", "pos_a", "S02", 9 * 60, 22 * 60 + 30, START, 0.8),
    Store("CHA", "Chandra", "1003", "North", "pos_a", "S03", 9 * 60, 22 * 60 + 30, START, 1.2),
    Store("DEV", "Devi Night Mart", "1004", "North", "pos_a", "S04", 16 * 60, 25 * 60 + 30, START, 0.6),
    Store("MAR", "Marina", "2001", "South", "pos_b", "770101", 8 * 60, 22 * 60, POS_B_START, 1.0),
    Store("SIL", "Silver Bay", "2002", "South", "pos_b", "770102", 8 * 60, 22 * 60, POS_B_START, 0.7),
]
BY_REF = {s.pos_ref: s for s in STORES}
BY_PLANT = {s.plant_code: s for s in STORES}

# category_code, category name, department, division, stock unit, tax %, popularity, item names
CATEGORIES = [
    ("GRO-RICE", "Rice", "Staples", "Grocery", "pack", 5, 3.0,
     ["Sona Masoori Rice 1kg", "Basmati Rice 1kg", "Basmati Rice 5kg", "Ponni Rice 5kg", "Brown Rice 1kg", "Matta Rice 5kg"]),
    ("GRO-OIL", "Edible oil", "Staples", "Grocery", "pack", 5, 2.0,
     ["Sunflower Oil 1L", "Groundnut Oil 1L", "Coconut Oil 500ml", "Mustard Oil 1L", "Rice Bran Oil 1L", "Sesame Oil 500ml"]),
    ("GRO-PULSE", "Pulses", "Staples", "Grocery", "pack", 5, 2.0,
     ["Toor Dal 1kg", "Moong Dal 500g", "Chana Dal 1kg", "Urad Dal 500g", "Masoor Dal 500g", "Rajma 500g", "Kabuli Chana 1kg"]),
    ("GRO-SPICE", "Spices", "Staples", "Grocery", "pack", 5, 1.2,
     ["Turmeric Powder 200g", "Chilli Powder 200g", "Coriander Powder 200g", "Garam Masala 100g", "Cumin Seeds 100g", "Black Pepper 100g"]),
    ("FV-VEG", "Vegetables", "Fresh", "Fresh", "kg", 0, 4.0,
     ["Onion", "Tomato", "Potato", "Carrot", "Beans", "Cabbage", "Cauliflower", "Green Chilli", "Ginger", "Brinjal"]),
    ("FV-FRUIT", "Fruit", "Fresh", "Fresh", "kg", 0, 2.5,
     ["Banana Robusta", "Apple Shimla", "Orange Nagpur", "Papaya", "Pomegranate", "Grapes Green", "Watermelon"]),
    ("DAI-MILK", "Milk", "Dairy", "Fresh", "pack", 0, 4.0,
     ["Toned Milk 500ml", "Full Cream Milk 500ml", "Toned Milk 1L", "Buttermilk 200ml"]),
    ("DAI-CURD", "Curd and paneer", "Dairy", "Fresh", "pack", 5, 2.0,
     ["Curd 400g", "Curd 1kg", "Paneer 200g", "Butter 100g", "Ghee 500ml"]),
    ("BAK-BREAD", "Bread", "Bakery", "Fresh", "pack", 0, 2.5,
     ["White Bread 400g", "Brown Bread 400g", "Multigrain Bread 400g", "Pav 6pc", "Rusk 300g"]),
    ("SNK-CHIPS", "Chips and namkeen", "Snacks", "Grocery", "pack", 12, 2.0,
     ["Potato Chips Salted 90g", "Potato Chips Masala 90g", "Banana Chips 200g", "Mixture 400g", "Bhujia 400g", "Murukku 200g"]),
    ("BEV-JUICE", "Juices", "Beverages", "Grocery", "pack", 12, 1.5,
     ["Mango Drink 1L", "Orange Juice 1L", "Mixed Fruit Juice 1L", "Lemon Drink 600ml", "Coconut Water 200ml"]),
    ("HOM-CLEAN", "Cleaning", "Home care", "Home and personal", "pack", 18, 1.0,
     ["Dishwash Liquid 500ml", "Floor Cleaner 1L", "Detergent Powder 1kg", "Detergent Liquid 1L", "Toilet Cleaner 500ml", "Glass Cleaner 500ml"]),
    ("PC-SOAP", "Soap and body wash", "Personal care", "Home and personal", "pack", 18, 1.2,
     ["Bath Soap 100g", "Sandal Soap 125g", "Body Wash 250ml", "Hand Wash 200ml", "Neem Soap 100g"]),
    ("PC-HAIR", "Hair care", "Personal care", "Home and personal", "pack", 18, 0.8,
     ["Shampoo 180ml", "Coconut Hair Oil 300ml", "Conditioner 180ml", "Hair Gel 100g"]),
    # Festive items arrive in a category the business has not put in its hierarchy yet (an unmapped bucket).
    ("SEA-FESTIVE", "Festive", None, None, "pack", 12, 0.6,
     ["Sweet Box 500g", "Dry Fruit Gift Pack", "Diya Set", "Rangoli Colours"]),
]

PRICE_RANGE = {  # rough MRP band per category, in rupees per stock unit
    "GRO-RICE": (70, 520), "GRO-OIL": (110, 260), "GRO-PULSE": (70, 190), "GRO-SPICE": (40, 160),
    "FV-VEG": (20, 140), "FV-FRUIT": (40, 220), "DAI-MILK": (25, 70), "DAI-CURD": (40, 320),
    "BAK-BREAD": (30, 70), "SNK-CHIPS": (20, 110), "BEV-JUICE": (25, 130), "HOM-CLEAN": (60, 260),
    "PC-SOAP": (35, 190), "PC-HAIR": (90, 260), "SEA-FESTIVE": (150, 900),
}

# Items the South POS sells that the back office has never heard of (a local bakery and a hot counter).
POS_B_LOCAL_ONLY = [
    ("B-LOC-01", "DOSA BATTER 1KG", 85.0, 0), ("B-LOC-02", "IDLI BATTER 1KG", 80.0, 0),
    ("B-LOC-03", "FRESH VADA 4PC", 40.0, 5), ("B-LOC-04", "TEA 150ML", 15.0, 5),
    ("B-LOC-05", "BANANA CAKE SLICE", 30.0, 5),
]


# On 1 April merchandising moves three items to another category. The back office overwrites the row:
# it keeps no history (lesson D06).
RECATEGORISED = {
    "Buttermilk 200ml": ("BEV-JUICE", "2026-04-01"),
    "Ghee 500ml": ("GRO-OIL", "2026-04-01"),
    "Rusk 300g": ("SNK-CHIPS", "2026-04-01"),
}


def ist_to_utc(day: dt.date, minutes: int) -> dt.datetime:
    """A minute offset from local midnight on `day` (may exceed 24h) as an aware UTC datetime."""
    local = dt.datetime.combine(day, dt.time(0, 0), tzinfo=IST) + dt.timedelta(minutes=minutes)
    return local.astimezone(UTC)


def days(a: dt.date, b: dt.date):
    """Every date from a to b inclusive."""
    for i in range((b - a).days + 1):
        yield a + dt.timedelta(days=i)
