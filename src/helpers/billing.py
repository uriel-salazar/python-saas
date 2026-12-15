import stripe
import time
from decouple import config
from django.core.exceptions import ImproperlyConfigured
import helpers.billing
from . import date_utils

DJANGO_DEBUG = config("DEBUG", default=False, cast=bool)
STRIPE_SECRET_KEY = config(
    "STRIPE_SECRET_KEY",
    default=config(
        "STRIPE_API_KEY",
        default=config("STRIPE.API_KEY", default="", cast=str),
        cast=str,
    ),
    cast=str,
)

if STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY
else:
    stripe.api_key = None
if "sk_test" in STRIPE_SECRET_KEY and not DJANGO_DEBUG:
    raise ValueError("Invalid Stripe key for product")



def serialize_subscription_data(subscription_response):
   
    status = subscription_response.status
    sub_item= subscription_response["items"]["data"][0]
    
    current_period_start = date_utils.timestamp_as_datetime(sub_item.current_period_start)
    current_period_end = date_utils.timestamp_as_datetime(sub_item.current_period_end)
    
    cancel_at_period_end =subscription_response.cancel_at_period_end
    return {
            'current_period_start':current_period_start,
            'current_period_end':current_period_end,
            'status':status,
            'cancel_at_period_end':getattr(
                subscription_response, 'cancel_at_period_end', False),
            'cancel_at_period_end':cancel_at_period_end,
    }
    
    
def create_customer(name = '',email = '',metadata = {},raw=False):
    """ Creates a customer for stripe 
    Returns:
        stripe_id
    """
    response = stripe.Customer.create(name = name, email=email,
                                      metadata=metadata)
    if raw:
        return response
    stripe_id=response.id
    return stripe_id

def create_product(name = '',email = '',metadata = {},raw=False):
    response = stripe.Product.create(name = name,
                                      metadata=metadata)
    if raw:
        return response
    stripe_id=response.id
    return stripe_id

def create_price(currency = "usd",
                unit_amount = 9999,
                interval = "month",
                product = None,
                metadata = {},
                raw = False,
                ):
        if product is None:
            return None 
        response =  stripe.Price.create(
            currency = currency,
            unit_amount = unit_amount,
            recurring = {"interval": interval},
            product = product,
            metadata = metadata 
        )
        if raw:
            return response
        stripe_id=response.id
        return stripe_id
    

def start_session_checkout(customer_id,
          success_url = "",
          price_stripe_id = '',
          cancel_url = '',
          raw = True):
    
    if not success_url.endswith('?session_id={CHECKOUT_SESSION_ID}'):
        success_url = f"{success_url}?session_id={{CHECKOUT_SESSION_ID}}"
        
    params = dict(
            customer = customer_id,
            success_url = success_url,
            line_items = [{"price":price_stripe_id,"quantity":1}],
            mode = "subscription",
    )
    if cancel_url:
        params["cancel_url"] = cancel_url
        
    response = stripe.checkout.Session.create(**params)
    
    if raw:   
        return response
    
    return response.url


def get_checkout_session(stripe_id, raw = False):
    response = stripe.checkout.Session.retrieve(
        stripe_id,
        )
    if raw:
        return response
    return response.url

def get_subscription(stripe_id,raw = False):
     response = stripe.Subscription.retrieve(
            stripe_id,
            )
     if raw:
            return response
     return serialize_subscription_data(response)
 


def cancel_subscription(stripe_id, reason='', raw=True, feedback='other',
                        cancel_at_period_end=False):
    # details about why this subscription is cancelled
    try:
        if cancel_at_period_end:
            response = stripe.Subscription.cancel(
                stripe_id,
                cancel_at_period_end = cancel_at_period_end,
                cancellation_details = {'comment': reason, "feedback": reason},
            )

    except stripe.error.InvalidRequestError:
        return None

    if raw:
        return response
    return serialize_subscription_data(response)

 
def get_checkout_customer_plan(session_id):
    """ Sets up plan chosen by the user, with data like customer id,
    plan id and period start.
    
    Returns: Data dict with Customer plan
    """
    checkout_r = get_checkout_session(session_id,
    raw = True)
    customer_id = checkout_r.customer 
    sub_stripe_id = checkout_r.subscription
        
    sub_r = helpers.billing.get_subscription(sub_stripe_id, raw=True)
    subscription_data = serialize_subscription_data(sub_r)

    sub_item = sub_r["items"]["data"][0]
    if not sub_item:
        raise IndexError()

    if hasattr(sub_item, 'price'):
        sub_plan = sub_item.price.id
    elif hasattr(sub_item, 'plan'):
        sub_plan = sub_item.plan.id
    else:
        sub_plan = None

    now = date_utils.timestamp_as_datetime(time.time())
    current_period_start = date_utils.timestamp_as_datetime(
        sub_item.current_period_start
    )

    current_period_end = date_utils.timestamp_as_datetime(
        sub_item.current_period_end
    )
    original_period_start = (
        date_utils.timestamp_as_datetime(sub_r.created)
        if hasattr(sub_r,'created') else current_period_start
        
    )
    data = {
        "customer_id":customer_id,
        'plan_id':sub_plan, 
        'sub_stripe_id':sub_stripe_id,
        **subscription_data,
    }
    return data

