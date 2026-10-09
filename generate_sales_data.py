import random
import os
from datetime import date, datetime, timedelta

import pandas as pd

# Same seed = same data every time you run this file
random.seed(42)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

NUM_CUSTOMERS = 100
NUM_ORDERS = 400
START_DATE = date(2026, 7, 1)
END_DATE = date(2026, 9, 30)

ZONES = ["Zone East", "Zone West", "Zone North", "Zone South"]


# =====================================================================
# PRODUCTS - one fixed id, price and cost per product
# =====================================================================
# (name, category, importance, selling price, purchase cost, popularity)
# popularity = how often the product is picked (higher = more orders)
product_list = [
    ("Milk 1L",            "Dairy",               "Essential",             68,  58, 30),
    ("Curd 400g",          "Dairy",               "Essential",             45,  37, 14),
    ("Paneer 200g",        "Dairy",               "Important",             95,  76, 10),
    ("Imported Cheese",    "Dairy",               "Premium/non-essential", 450, 340, 3),
    ("Banana 1 dozen",     "Fruits & Vegetables", "Essential",             60,  42, 18),
    ("Apple 1kg",          "Fruits & Vegetables", "Important",             180, 135, 10),
    ("Onion 1kg",          "Fruits & Vegetables", "Essential",             40,  30, 20),
    ("Tomato 1kg",         "Fruits & Vegetables", "Essential",             35,  25, 18),
    ("Rice 5kg",           "Staples",             "Essential",             420, 365, 9),
    ("Atta 5kg",           "Staples",             "Essential",             280, 245, 8),
    ("Toor Dal 1kg",       "Staples",             "Important",             160, 136, 6),
    ("Sunflower Oil 1L",   "Staples",             "Important",             150, 128, 7),
    ("Bread",              "Bakery",              "Essential",             50,  38, 20),
    ("Cookies",            "Bakery",              "Discretionary",         40,  28, 10),
    ("Chips",              "Snacks",              "Discretionary",         30,  20, 16),
    ("Namkeen 400g",       "Snacks",              "Discretionary",         110, 80, 6),
    ("Dark Chocolate",     "Snacks",              "Premium/non-essential", 199, 140, 4),
    ("Cola 750ml",         "Beverages",           "Discretionary",         45,  32, 14),
    ("Orange Juice 1L",    "Beverages",           "Important",             130, 98, 5),
    ("Cold Coffee",        "Beverages",           "Premium/non-essential", 90,  60, 6),
    ("Soap (pack of 4)",   "Personal Care",       "Important",             160, 120, 5),
    ("Shampoo 340ml",      "Personal Care",       "Important",             320, 245, 3),
    ("Toothpaste",         "Personal Care",       "Essential",             110, 85, 5),
    ("Face Wash",          "Personal Care",       "Premium/non-essential", 250, 170, 2),
]

products = []
for number, row in enumerate(product_list, start=1):
    name, category, importance, price, cost, popularity = row
    products.append({
        "product_id": f"PROD{number:03d}",
        "product_name": name,
        "product_category": category,
        "category_importance": importance,
        "price": price,
        "cost": cost,
        "popularity": popularity,
    })


def random_date(start, end):
    return start + timedelta(days=random.randint(0, (end - start).days))


# =====================================================================
# CUSTOMERS - segment matches the order count and basket value
# =====================================================================
customers = []
for number in range(1, NUM_CUSTOMERS + 1):
    segment = random.choices(
        ["New", "Occasional", "Frequent", "Loyal", "High-Value", "Discount-Sensitive"],
        weights=[15, 25, 20, 15, 10, 15])[0]

    if segment == "New":
        lifetime_orders = random.randint(1, 4)
        registration = random_date(date(2026, 5, 1), date(2026, 7, 15))
    elif segment == "Occasional":
        lifetime_orders = random.randint(5, 20)
        registration = random_date(date(2024, 1, 1), date(2026, 3, 1))
    elif segment == "Frequent":
        lifetime_orders = random.randint(30, 80)
        registration = random_date(date(2023, 6, 1), date(2025, 12, 1))
    elif segment == "Loyal":
        lifetime_orders = random.randint(80, 150)
        registration = random_date(date(2023, 1, 1), date(2024, 12, 1))
    elif segment == "High-Value":
        lifetime_orders = random.randint(20, 60)
        registration = random_date(date(2023, 6, 1), date(2025, 12, 1))
    else:
        lifetime_orders = random.randint(10, 40)
        registration = random_date(date(2024, 1, 1), date(2026, 3, 1))

    customers.append({
        "customer_id": f"CUST{number:03d}",
        "customer_name": f"Customer_{number}",
        "age_group": random.choice(["18-24", "25-34", "35-44", "45+"]),
        "city_zone": random.choices(ZONES, weights=[35, 25, 25, 15])[0],
        "registration_date": registration.isoformat(),
        "acquisition_channel": random.choice(["Organic", "Social Media", "Paid Ads", "Referrals"]),
        "customer_segment": segment,
        "membership_status": "Active" if segment in ["Loyal", "High-Value", "Frequent"] and random.random() < 0.7 else "Inactive",
        "discount_sensitivity": "High" if segment == "Discount-Sensitive" else random.choice(["Low", "Medium"]),
    })

# How often each segment orders in this period (used to pick customers for orders)
order_weight = {"New": 1, "Occasional": 2, "Frequent": 5, "Loyal": 7, "High-Value": 4, "Discount-Sensitive": 3}


# =====================================================================
# DISCOUNTS - realistic campaigns (percentage is 5-30%, always capped)
# =====================================================================
categories = sorted(set(p["product_category"] for p in products))
discounts = []
for number in range(1, 21):
    discount_type = random.choice(["Percentage", "Flat", "Free Delivery"])
    if discount_type == "Percentage":
        value = random.choice([5, 10, 15, 20, 25, 30])
        maximum = random.choice([50, 75, 100, 150])
    elif discount_type == "Flat":
        value = random.choice([20, 30, 50, 75, 100])
        maximum = value
    else:
        value = 25        # waives the 25 rupee delivery fee
        maximum = 25

    start = random_date(date(2026, 6, 15), date(2026, 9, 1))
    discounts.append({
        "discount_id": f"DISC{number:03d}",
        "campaign_name": f"Campaign_{number}",
        "discount_type": discount_type,
        "discount_value": value,
        "maximum_discount": maximum,
        "minimum_order_value": random.choice([99, 199, 299, 399, 499]),
        "eligible_customer_segment": random.choice(["All", "All", "New", "Loyal", "Frequent", "Discount-Sensitive"]),
        "eligible_category": random.choice(["All", "All"] + categories),
        "funding_source": random.choice(["Platform-funded", "Brand-funded", "Shared-funded"]),
        "campaign_start_date": start.isoformat(),
        "campaign_end_date": (start + timedelta(days=random.randint(14, 45))).isoformat(),
        "campaign_objective": random.choice(["Acquisition", "Retention", "AOV Increase"]),
    })


def find_discount(customer, order_day, subtotal, item_categories):
    """Return one random campaign this order qualifies for, or None.
    Not every customer applies a coupon, so 40% of the time it is None."""
    if random.random() < 0.4:
        return None
    eligible = []
    for d in discounts:
        if not (d["campaign_start_date"] <= order_day.isoformat() <= d["campaign_end_date"]):
            continue
        if subtotal < d["minimum_order_value"]:
            continue
        if d["eligible_customer_segment"] not in ["All", customer["customer_segment"]]:
            continue
        if d["eligible_category"] != "All" and d["eligible_category"] not in item_categories:
            continue
        eligible.append(d)
    return random.choice(eligible) if eligible else None


# =====================================================================
# ORDERS + ORDER ITEMS + ORDER ECONOMICS
# =====================================================================
orders = []
order_items = []
economics = []
last_order = {}      # customer_id -> (order_id, date) of their previous order

# Make the order dates first and sort them, so "previous order" is correct
order_days = sorted(random_date(START_DATE, END_DATE) for _ in range(NUM_ORDERS))
weights = [order_weight[c["customer_segment"]] for c in customers]

item_number = 1
for number, order_day in enumerate(order_days, start=1):
    order_id = f"ORD{number:04d}"
    customer = random.choices(customers, weights=weights)[0]

    # Pick 1-6 different products for this basket
    basket_size = random.choices([1, 2, 3, 4, 5, 6], weights=[15, 25, 25, 18, 10, 7])[0]
    if customer["customer_segment"] == "High-Value":
        basket_size = min(basket_size + 2, 8)
    basket = []
    while len(basket) < basket_size:
        product = random.choices(products, weights=[p["popularity"] for p in products])[0]
        if product not in basket:
            basket.append(product)

    subtotal = 0
    item_categories = set()
    for product in basket:
        quantity = random.choices([1, 2, 3], weights=[65, 25, 10])[0]
        subtotal += quantity * product["price"]
        item_categories.add(product["product_category"])
        order_items.append({
            "order_item_id": f"ITEM{item_number:05d}",
            "order_id": order_id,
            "product_id": product["product_id"],
            "product_name": product["product_name"],
            "product_category": product["product_category"],
            "category_importance": product["category_importance"],
            "quantity": quantity,
            "unit_selling_price": product["price"],
            "unit_purchase_cost": product["cost"],
            "brand_funding_per_unit": random.choice([0, 0, 0, 1, 2, 3]),
            "wastage_cost": random.choice([0, 0, 0, 0, 1, 2]) if product["product_category"] in ["Dairy", "Fruits & Vegetables", "Bakery"] else 0,
            "stockout_flag": random.random() < 0.04,
        })
        item_number += 1

    # Money: discount -> delivery fee -> tax -> total
    delivery_fee = 0 if subtotal >= 499 else 25
    discount = find_discount(customer, order_day, subtotal, item_categories)
    discount_amount = 0
    if discount and discount["discount_type"] == "Free Delivery" and delivery_fee == 0:
        discount = None                  # delivery was already free, so the campaign isn't used
    if discount:
        if discount["discount_type"] == "Percentage":
            discount_amount = min(round(subtotal * discount["discount_value"] / 100), discount["maximum_discount"])
        elif discount["discount_type"] == "Flat":
            discount_amount = discount["discount_value"]
        else:
            discount_amount = delivery_fee   # the waived delivery fee
    platform_fee = 5
    # 5% tax on the items after an item discount (free delivery doesn't change tax)
    item_discount = 0 if (discount and discount["discount_type"] == "Free Delivery") else discount_amount
    tax = round((subtotal - item_discount) * 0.05, 2)
    total = round(subtotal - discount_amount + delivery_fee + platform_fee + tax, 2)

    payment_mode = random.choices(["UPI", "Card", "Wallet", "COD"], weights=[45, 20, 15, 20])[0]
    status = random.choices(["Delivered", "Cancelled", "Refunded"], weights=[88, 6, 6])[0]
    if status == "Delivered":
        refund = 0.0
    elif status == "Cancelled":
        refund = 0.0 if payment_mode == "COD" else total   # COD was never paid
    else:
        refund = round(total * random.choice([0.25, 0.5, 1.0]), 2)

    order_time = f"{random.choices(range(7, 24), weights=[3,6,6,4,3,4,5,4,3,4,6,8,9,8,6,4,2])[0]:02d}:{random.randint(0,59):02d}:{random.randint(0,59):02d}"
    orders.append({
        "order_id": order_id,
        "customer_id": customer["customer_id"],
        "order_date": order_day.isoformat(),
        "order_time": order_time,
        "order_status": status,
        "payment_mode": payment_mode,
        "item_subtotal": subtotal,
        "discount_id": discount["discount_id"] if discount else None,
        "discount_amount": discount_amount,
        "delivery_fee": delivery_fee,
        "platform_fee": platform_fee,
        "tax_amount": tax,
        "refund_amount": refund,
        "total_customer_payment": 0.0 if (status == "Cancelled" and payment_mode == "COD") else total,
        "city_zone": customer["city_zone"],
    })

    # Delivery costs
    previous = last_order.get(customer["customer_id"])
    distance = round(random.uniform(0.5, 5.0), 2)
    promised = random.choice([10, 15, 20])
    late_minutes = max(-3, round(random.gauss(distance * 1.2 - 2, 4)))
    economics.append({
        "order_id": order_id,
        "customer_id": customer["customer_id"],
        "previous_order_id": previous[0] if previous else None,
        "is_repeat_order": previous is not None,
        "days_since_previous_order": (order_day - previous[1]).days if previous else None,
        "delivery_distance_km": distance,
        "rider_payout": round(25 + 6 * distance),
        "picking_packing_cost": 8 + 3 * len(basket),
        "packaging_cost": 5 + 2 * len(basket),
        "payment_processing_cost": 4.0 if payment_mode == "COD" else round(total * 0.02, 2),
        "customer_support_cost": random.choice([20, 30, 40]) if status != "Delivered" else random.choice([0, 0, 0, 0, 5]),
        "allocated_overhead": 8.0,
        "delivery_batch_size": random.choices([1, 2, 3], weights=[60, 30, 10])[0],
        "promised_delivery_minutes": promised,
        "actual_delivery_minutes": promised + late_minutes if status != "Cancelled" else None,
        "delivery_failure_cost": random.choice([30, 50, 70]) if status == "Cancelled" else 0,
        "other_fulfillment_cost": random.randint(3, 8),
    })
    last_order[customer["customer_id"]] = (order_id, order_day)


# =====================================================================
# Customer totals come from the real orders (so they always match)
# =====================================================================
orders_df = pd.DataFrame(orders)
for c in customers:
    mine = orders_df[orders_df["customer_id"] == c["customer_id"]]
    # lifetime count = older orders (before July) + orders in this data
    c["lifetime_order_count"] = len(mine) + {"New": 0, "Occasional": 4, "Frequent": 25,
                                             "Loyal": 70, "High-Value": 15,
                                             "Discount-Sensitive": 8}[c["customer_segment"]]
    c["average_basket_value"] = round(mine["item_subtotal"].mean()) if len(mine) else 0
    c["repeat_order_frequency"] = "High" if len(mine) >= 7 else "Medium" if len(mine) >= 3 else "Low"

customer_columns = ["customer_id", "customer_name", "age_group", "city_zone", "registration_date",
                    "acquisition_channel", "customer_segment", "membership_status",
                    "lifetime_order_count", "average_basket_value", "repeat_order_frequency",
                    "discount_sensitivity"]


# =====================================================================
# SAVE
# =====================================================================
orders_df.to_csv(os.path.join(BASE_DIR, "orders.csv"), index=False)
pd.DataFrame(order_items).to_csv(os.path.join(BASE_DIR, "order_items.csv"), index=False)
pd.DataFrame(economics).to_csv(os.path.join(BASE_DIR, "order_economics.csv"), index=False)
pd.DataFrame(customers)[customer_columns].to_csv(os.path.join(BASE_DIR, "customers.csv"), index=False)
pd.DataFrame(discounts).to_csv(os.path.join(BASE_DIR, "discounts.csv"), index=False)

print(f"Saved {len(customers)} customers, {len(discounts)} discounts, "
      f"{len(orders)} orders, {len(order_items)} order items.")
