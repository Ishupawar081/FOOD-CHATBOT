from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import db_helper
import generic_helper

app = FastAPI()

# Store ongoing orders in-memory
inprogress_orders = {}

@app.get("/test")
async def test():
    return {"status": "server is running"}



@app.post("/")
async def handle_request(request: Request):
    payload = await request.json()
    print("DEBUG: Received payload:", payload)

    # Extract Dialogflow info
    intent = payload['queryResult']['intent']['displayName']
    parameters = payload['queryResult']['parameters']
    output_contexts = payload['queryResult']['outputContexts']
    session_id = generic_helper.extract_session_id(output_contexts[0]["name"])
    print(f"DEBUG: Intent = {intent}, Session ID = {session_id}, Parameters = {parameters}")

    intent_handler_dict = {
        'order.add-context: ongoing-order': add_to_order,
        'order.remove-context: ongoing-order': remove_from_order,
        'order.complete-context: ongoing-order': complete_order,
        'track.order-context: ongoing-tracking': track_order
    }

    if intent not in intent_handler_dict:
        return JSONResponse(content={"fulfillmentText": "Sorry, I did not understand that."})

    return intent_handler_dict[intent](parameters, session_id)


def save_to_db(order: dict):
    next_order_id = db_helper.get_next_order_id()
    print("DEBUG: Saving order:", order)
    print("DEBUG: Next order ID:", next_order_id)

    for food_item, quantity in order.items():
        rcode = db_helper.insert_order_item(food_item, quantity, next_order_id)
        print(f"DEBUG: Insert {food_item} x{quantity}, Return code: {rcode}")
        if rcode == -1:
            print("ERROR: Failed to insert order item")
            return -1

    db_helper.insert_order_tracking(next_order_id, "in progress")
    print(f"DEBUG: Order {next_order_id} inserted and tracking started")
    return next_order_id


def complete_order(parameters: dict, session_id: str):
    if session_id not in inprogress_orders:
        fulfillment_text = "I'm having trouble finding your order. Please place a new order."
        print(f"DEBUG: Session ID {session_id} not found in inprogress_orders")
    else:
        order = inprogress_orders[session_id]
        order_id = save_to_db(order)

        if order_id == -1:
            fulfillment_text = "Sorry, I couldn't process your order due to a backend error. Please try again."
        else:
            order_total = db_helper.get_total_order_price(order_id)
            fulfillment_text = f"Awesome. We have placed your order. " \
                               f"Here is your order id # {order_id}. " \
                               f"Your order total is {order_total} which you can pay at the time of delivery!"
            print(f"DEBUG: Order completed: ID={order_id}, Total={order_total}")

        del inprogress_orders[session_id]

    return JSONResponse(content={"fulfillmentText": fulfillment_text})


def add_to_order(parameters: dict, session_id: str):
    food_items = parameters.get("food-item", [])
    quantities = parameters.get("number", [])

    if not food_items or len(food_items) != len(quantities):
        fulfillment_text = "Please specify food items and quantities clearly."
    else:
        current_order = inprogress_orders.get(session_id, {})
        current_order.update(dict(zip(food_items, quantities)))
        inprogress_orders[session_id] = current_order
        order_str = generic_helper.get_str_from_food_dict(current_order)
        fulfillment_text = f"So far you have: {order_str}. Anything else?"

    return JSONResponse(content={"fulfillmentText": fulfillment_text})


def remove_from_order(parameters: dict, session_id: str):
    if session_id not in inprogress_orders:
        return JSONResponse(content={"fulfillmentText": "I couldn't find your order. Please place a new order."})

    food_items = parameters.get("food-item", [])
    current_order = inprogress_orders[session_id]
    print(f"DEBUG: Removing items {food_items} from order {current_order}")

    removed_items = []
    no_such_items = []

    for item in food_items:
        if item not in current_order:
            no_such_items.append(item)
        else:
            removed_items.append(item)
            del current_order[item]

    fulfillment_text = ""
    if removed_items:
        fulfillment_text += f"Removed {','.join(removed_items)} from your order. "
    if no_such_items:
        fulfillment_text += f"Your current order does not have {','.join(no_such_items)}. "

    if current_order:
        order_str = generic_helper.get_str_from_food_dict(current_order)
        fulfillment_text += f"Here is what is left in your order: {order_str}"
    else:
        fulfillment_text += "Your order is now empty."

    print(f"DEBUG: Updated order for session {session_id}: {current_order}")
    return JSONResponse(content={"fulfillmentText": fulfillment_text})


def track_order(parameters: dict, session_id: str):
    # Dialogflow sends "number" for tracking
    order_id = parameters.get('number')

    if isinstance(order_id, list):
        order_id = order_id[0]  # Take first element if array

    try:
        order_id = int(order_id)
    except (ValueError, TypeError):
        return JSONResponse(content={"fulfillmentText": "Invalid order ID."})

    order_status = db_helper.get_order_status(order_id)
    if order_status:
        fulfillment_text = f"The order status for order id {order_id} is: {order_status}"
    else:
        fulfillment_text = f"No order found with order id {order_id}"

    print(f"DEBUG: Tracking order {order_id}, status={order_status}")
    return JSONResponse(content={"fulfillmentText": fulfillment_text})
