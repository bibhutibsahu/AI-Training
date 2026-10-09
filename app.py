import json
import os
import pandas as pd
from google import genai
from google.genai import types
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

MODEL = "gemini-flash-lite-latest"
DEBUG = True            # True = show tool calls, tool results and token usage
MAX_TOOL_ROUNDS = 6     # max tool calls for one user question


# =====================================================================
# DATA - the five sales CSV files (run generate_sales_data.py to rebuild them)
# =====================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

orders_df = pd.read_csv(os.path.join(BASE_DIR, "orders.csv"))
customers_df = pd.read_csv(os.path.join(BASE_DIR, "customers.csv"))
discounts_df = pd.read_csv(os.path.join(BASE_DIR, "discounts.csv"))
order_items_df = pd.read_csv(os.path.join(BASE_DIR, "order_items.csv"))
order_economics_df = pd.read_csv(os.path.join(BASE_DIR, "order_economics.csv"))

# ---- Ready-made columns, so Gemini never has to do maths itself ----
items = order_items_df.copy()
items["revenue"] = items["quantity"] * items["unit_selling_price"]
items["cost"] = items["quantity"] * items["unit_purchase_cost"]
items["gross_margin"] = items["revenue"] - items["cost"]

orders = orders_df.copy()
orders["month"] = orders["order_date"].str[:7]
orders["order_hour"] = orders["order_time"].str[:2].astype(int)
orders["net_revenue"] = orders["total_customer_payment"] - orders["refund_amount"]

economics = order_economics_df.copy()
economics["delivery_cost"] = economics[[
    "rider_payout", "picking_packing_cost", "packaging_cost", "payment_processing_cost",
    "customer_support_cost", "allocated_overhead", "delivery_failure_cost", "other_fulfillment_cost",
]].sum(axis=1)
economics["delay_minutes"] = economics["actual_delivery_minutes"] - economics["promised_delivery_minutes"]
economics["is_late"] = economics["delay_minutes"] > 0

customer_columns = ["customer_id", "customer_segment", "age_group", "acquisition_channel", "membership_status"]

# Table 1 "sales": one row per product in an order (+ order and customer details)
sales_table = items.merge(
    orders[["order_id", "customer_id", "order_date", "month", "order_status", "payment_mode", "city_zone"]],
    on="order_id", how="left",
).merge(customers_df[customer_columns], on="customer_id", how="left")

# Table 2 "orders": one row per order (+ delivery costs and customer details)
item_margin = items.groupby("order_id")["gross_margin"].sum().rename("gross_margin")
orders_table = orders.merge(
    economics.drop(columns=["customer_id"]), on="order_id", how="left",
).merge(item_margin, on="order_id", how="left").merge(
    customers_df[customer_columns], on="customer_id", how="left",
).merge(
    discounts_df[["discount_id", "campaign_name", "discount_type", "funding_source", "campaign_objective"]],
    on="discount_id", how="left",
)
orders_table["contribution_margin"] = (orders_table["gross_margin"] - orders_table["discount_amount"]
                                       + orders_table["delivery_fee"] + orders_table["platform_fee"]
                                       - orders_table["delivery_cost"])

tables = {
    "sales": sales_table,
    "orders": orders_table,
    "customers": customers_df,
    "discounts": discounts_df,
}


# =====================================================================
# SMALL HELPERS
# =====================================================================

# Every tool returns one of these two shapes
def ok(data):
    return {"status": "ok", "data": data}


def error(message, next_step):
    return {"status": "error", "message": message, "next_step": next_step}


# DataFrame -> list of plain Python dicts (empty values become None)
def to_records(df):
    return json.loads(df.to_json(orient="records"))


# =====================================================================
# TOOLS
# =====================================================================

def describe_table(table=None):
    """Show the columns of a table and the values in its text columns (no full data)."""
    print("Describe Table Tool Accessed")

    if table not in tables:
        return error(f"Unknown table '{table}'.", f"Use one of: {', '.join(tables)}.")

    df = tables[table]
    columns = {}
    for column in df.columns:
        if df[column].dtype == object or df[column].dtype == bool:
            values = df[column].dropna().unique()
            if len(values) <= 25:
                columns[column] = {"type": "text", "values": [str(v) for v in values]}
            else:
                columns[column] = {"type": "text", "unique_values": int(len(values)), "example": str(values[0])}
        else:
            columns[column] = {"type": "number", "min": float(df[column].min()), "max": float(df[column].max())}

    return ok({"table": table, "rows": len(df), "columns": columns})


def analyze(table=None, metric=None, agg="sum", group_by=None, filters=None, top=None, pareto=False):
    """Group a table and calculate a number with pandas. Returns a small result table."""
    print("Analyze Tool Accessed")

    if table not in tables:
        return error(f"Unknown table '{table}'.", f"Use one of: {', '.join(tables)}.")
    df = tables[table]

    # group_by can be one column name or a list of column names
    if isinstance(group_by, str):
        group_by = [group_by]
    group_by = group_by or []

    # filters look like {"order_status": "Delivered"} or {"city_zone": ["Zone East", "Zone West"]}
    for column, value in (filters or {}).items():
        if column not in df.columns:
            return error(f"Column '{column}' is not in table '{table}'.",
                         "Call describe_table to see the column names.")
        if isinstance(value, list):
            df = df[df[column].astype(str).isin([str(v) for v in value])]
        else:
            df = df[df[column].astype(str) == str(value)]

    for column in group_by:
        if column not in df.columns:
            return error(f"Column '{column}' is not in table '{table}'.",
                         "Call describe_table to see the column names.")

    if agg not in ["sum", "mean", "count", "nunique", "min", "max", "median"]:
        return error(f"Unknown agg '{agg}'.", "Use sum, mean, count, nunique, min, max or median.")

    if agg == "count":
        metric = metric if metric in df.columns else df.columns[0]
    elif metric not in df.columns:
        return error(f"Column '{metric}' is not in table '{table}'.",
                     "Call describe_table to see the column names.")

    if df.empty:
        return error("No rows match these filters.", "Check the filter values with describe_table.")

    # The calculation itself
    if group_by:
        result = df.groupby(group_by)[metric].agg(agg).reset_index(name="value")
        result = result.sort_values("value", ascending=False)
        if pareto or agg in ["sum", "count"]:
            total = result["value"].sum()
            result["share_pct"] = (result["value"] / total * 100).round(1) if total else 0
            result["cumulative_pct"] = result["share_pct"].cumsum().round(1)
    else:
        result = pd.DataFrame([{"value": df[metric].agg(agg)}])

    result["value"] = result["value"].round(2)
    groups = len(result)
    if top:
        result = result.head(int(top))

    return ok({
        "calculation": f"{agg}({metric}) from {table}"
                       + (f" grouped by {', '.join(group_by)}" if group_by else "")
                       + (f" where {filters}" if filters else ""),
        "rows_used": len(df),
        "total_groups": groups,
        "result": to_records(result),
    })


# Picks the right tool by name and passes the arguments Gemini chose
def run_tool(tool_name, arguments):
    if tool_name == "describe_table":
        return describe_table(arguments.get("table"))
    elif tool_name == "analyze":
        return analyze(arguments.get("table"), arguments.get("metric"), arguments.get("agg", "sum"),
                       arguments.get("group_by"), arguments.get("filters"),
                       arguments.get("top"), arguments.get("pareto", False))
    else:
        return error(f"Unknown tool '{tool_name}'.", "Use only describe_table or analyze.")


# =====================================================================
# SYSTEM PROMPT
# =====================================================================
system_prompt = f"""
Act as a Senior Data Analyst for a quick-commerce grocery company (amounts in INR).
Data covers {orders['order_date'].min()} to {orders['order_date'].max()}.

RULES - follow them strictly:

1. NEVER CALCULATE YOURSELF. You never see the raw data. Every number in your answer
   must come from an "analyze" tool result. Never estimate or invent numbers.

2. TOOLS: Call ONE tool at a time. You will get its result, then you can call another tool or answer.
   - describe_table -> table : see columns and the allowed text values of a table.
   - analyze -> table, metric, agg, group_by (optional, column or list),
                filters (optional, {{"column": "value"}} or {{"column": ["v1", "v2"]}}),
                top (optional number), pareto (optional true/false)
     agg is one of: sum, mean, count, nunique, min, max, median.
     Results for sum/count include share_pct and cumulative_pct (use them for Pareto / 80-20).

3. TABLES and their useful columns:
   - sales (one row per product in an order): revenue, cost, gross_margin, quantity,
     product_name, product_category, category_importance, order_date, month, order_status,
     payment_mode, city_zone, customer_segment, age_group, stockout_flag
   - orders (one row per order): item_subtotal, discount_amount, delivery_fee, total_customer_payment,
     refund_amount, net_revenue, delivery_cost, gross_margin, contribution_margin, delay_minutes, is_late,
     delivery_distance_km, is_repeat_order, month, order_hour, order_status, payment_mode, city_zone,
     customer_segment, campaign_name, discount_type, funding_source, campaign_objective
   - customers: customer_segment, age_group, city_zone, acquisition_channel, membership_status,
     lifetime_order_count, average_basket_value
   - discounts: campaign details
   "Revenue" by product/category = sum of revenue in sales. Order-level money questions use orders.
   If unsure about a column or a text value, call describe_table first.

4. CLARIFY: If the question is vague (for example "revenue" could mean gross or net of refunds and
   it matters), ask ONE short clarifying question. Use the earlier chat for follow-up questions.

5. ERRORS: If a tool returns "status": "error", fix your arguments using "next_step" and try again,
   or tell the user simply what is missing.

6. When asked how you calculated something, describe the "calculation" text from the tool result.
   Do not claim you ran SQL.

REPLY FORMAT - always return only one JSON object, in one of these shapes:

To call a tool:
{{"thought": "<one short sentence>", "data_needed": true, "data": "<tool name>", "arguments": {{"<name>": "<value>"}}, "reprompt": false, "response": null}}

To ask a clarifying question:
{{"thought": "<one short sentence>", "data_needed": false, "data": null, "arguments": {{}}, "reprompt": true, "response": "<your question>"}}

To give the final answer:
{{"thought": "<one short sentence>", "data_needed": false, "data": null, "arguments": {{}}, "reprompt": false, "response": "<your answer>"}}

Keep answers short and concise. Use a short list for rankings.
"""


# =====================================================================
# GEMINI + MESSAGE HISTORY
# =====================================================================
# Chat session: context is kept in message_history (tool results are small summaries now)
message_history = []


def gemini_tool(user_prompt):
    if DEBUG:
        print("Gemini Tool Accessed")

    message_history.append({"role": "user", "parts": [{"text": user_prompt}]})

    # Sometimes Gemini sends back an empty reply - try up to 3 times
    for attempt in range(3):
        response = client.models.generate_content(
            model=MODEL,
            contents=message_history,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",   # forces pure JSON replies
                temperature=0.2,                         # low = less guessing, more consistent
            ),
        )

        if DEBUG and response.usage_metadata:
            usage = response.usage_metadata
            print(f"   tokens -> input: {usage.prompt_token_count} | output: {usage.candidates_token_count}")

        if response.text:
            message_history.append({"role": "model", "parts": [{"text": response.text}]})
            return response.text

        if DEBUG:
            print(f"   empty reply from Gemini, retrying ({attempt + 1}/3)")

    # Remove the unanswered message, otherwise the broken history makes every next call fail
    message_history.pop()
    raise RuntimeError("Gemini did not return a reply. Please ask again.")


def ask_gemini(user_prompt):
    reply = json.loads(gemini_tool(user_prompt))
    if not isinstance(reply, dict):
        raise json.JSONDecodeError("Reply is not a JSON object", str(reply), 0)
    return reply


# =====================================================================
# MAIN LOOP
# =====================================================================
print("Hi! I'm your sales data analyst. Ask me about revenue, products, customers,")
print("discounts or delivery. Type 'exit' to quit.\n")

while True:
    user_question = input("Enter your query: ").strip()

    if user_question.lower() in ["exit", "quit"]:
        break

    if user_question == "":
        continue

    try:
        response_json = ask_gemini(f"User question: {user_question}")

        # Tool loop: Gemini picks a tool + arguments, pandas runs it, we send back the result
        rounds = 0
        while response_json.get("data_needed") == True and rounds < MAX_TOOL_ROUNDS:
            tool_name = response_json.get("data")
            arguments = response_json.get("arguments") or {}

            if DEBUG:
                print(f"   thought: {response_json.get('thought')}")
                print(f"   -> tool call: {tool_name} {arguments}")

            result = run_tool(tool_name, arguments)

            if DEBUG:
                print(f"   <- tool result: {json.dumps(result, ensure_ascii=False)[:300]}")

            response_json = ask_gemini(f"Tool result for {tool_name}: {json.dumps(result, ensure_ascii=False)}")
            rounds = rounds + 1

        if response_json.get("data_needed") == True:
            print("Sorry, I couldn't finish that analysis. Could you rephrase the question?\n")
        elif response_json.get("response"):
            print(f"\n{response_json['response']}\n")
        else:
            print("Sorry, I don't have an answer for that. Could you rephrase your question?\n")

    except json.JSONDecodeError as problem:
        print(f"Invalid response from Gemini (not valid JSON): {problem}\n")

    except Exception as problem:
        print(f"Something went wrong: {problem}\n")
