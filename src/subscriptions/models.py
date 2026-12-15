import helpers.billing 
from django.db import models
from django.contrib.auth.models import Group,Permission
from django.conf import settings 
from django.db.models.signals import post_save
from django.urls import reverse 
User= settings.AUTH_USER_MODEL

ALLOW_COSTUM_GROUPS = True
SUBCRIPTION_PERMISSIONS = [
        ("advanced","Advanced Perm"),
        ("pro","Pro Perm"),
        ("basic","Basic Perm"),
        ("basic_ai","Basic AI Perm"),
    ]
class Subscription(models.Model):
    """ Subscription Plan Product """
    name =  models.CharField(max_length=120)
    subtitle = models.TextField(blank = True,null = True)
    active = models.BooleanField(default = True)
    groups = models.ManyToManyField(Group)
    
    permissions = models.ManyToManyField(Permission,
    limit_choices_to = {
        "content_type__app_label":"subscriptions",
        "codename__in":[x[0] for x in SUBCRIPTION_PERMISSIONS
        ]
        }
    )
    stripe_id = models.CharField(max_length =  120, null = True, blank = True)

    order = models.IntegerField(default = -1 , help_text = "Ordering on Django pricing page")
    featured = models.BooleanField(default = True ,help_text= """Feature on Django 
    pricing page""" )
    updated= models.DateTimeField(auto_now = True)
    timestamp = models.DateTimeField(auto_now_add = True)
    features = models.TextField(help_text=" Features for pricing", blank=True,null=True)

    def __str__(self):
        return self.name 
    class Meta:
            ordering = ['order','featured','-updated']
            permissions = SUBCRIPTION_PERMISSIONS
    
    def get_features_as_list(self):
        """ Orders the features as a list, the list iterates through a for and splits them with
        a blank space 
        """
        if not self.features:
            return []
        return [x.strip() for x in self.features.split("\n")]

    
    def save(self, *args, **kwargs):
        if not self.stripe_id:
                stripe_id = helpers.billing.create_product(name = self.name,
                metadata = {"subscription_plan_id":self.id},
                     raw = False) 
                self.stripe_id = stripe_id
        super().save(*args, **kwargs)
        
        

class SubscriptionPrice(models.Model):
    """ Subscription Price  = Stripe Price """
    class IntervalChoices(models.TextChoices):
        """
        The first value is what it gets stored in db, the seccond one is the django view.
        The user has two choices to choose from, monthly or yearly. 
        """
        MONTHLY = "month","Monthly"
        YEARLY = "year","Yearly"

    subscription = models.ForeignKey(Subscription, on_delete = models.SET_NULL,
    blank = True, null = True)
    stripe_id = models.CharField(max_length =  120, null = True, blank = True)
    interval = models.CharField(max_length = 120, default = IntervalChoices.MONTHLY,
                                choices = IntervalChoices.choices)
    price= models.DecimalField(max_digits =  10,decimal_places =  2 , default = 99.99)
    order = models.IntegerField(default = -1 , help_text = "Ordering on Django pricing page")
    featured = models.BooleanField(default = True ,help_text= """Feature on Django 
    pricing page""" )
    updated= models.DateTimeField(auto_now = True)
    timestamp = models.DateTimeField(auto_now_add = True)                            
                                
    class Meta:
        ordering = ["subscription__order","order", "-updated"]
        
    def get_checkout_url(self):
        return reverse("sub-price-checkout",
                       kwargs= {"price_id" : self.id}
        )
    @property
    def stripe_currency(self):
        return 'usd' 
    
    @property
    def display_sub_name(self):
        """ Displays subscription name if not, displays Plan by default

        Returns:
            Subscription's name 
        """
        if not self.subscription:
            return "Plan"
        return self.subscription.name

    
    @property
    def display_sub_subtitle(self):
        if not self.subscription:
                return "plan"
        return self.subscription.subtitle
    @property
    def display_features_list(self):
        """
        Displays features from subscription model (feature)
        """
        if not self.subscription:
            return []
        return self.subscription.get_features_as_list()
    
    @property
    def stripe_price(self):
        
        """
        Remove decimal places  
        """
        return int(self.price * 100 )
    
    @property
    def product_stripe_id(self):
        if not self.subscription:
            return None
        return self.subscription.stripe_id
    
    def save(self,*args, **kwargs):
        if ( not self.stripe_id and 
            self.product_stripe_id is not None):
        
        
            stripe_id = helpers.billing.create_price(
                currency = self.stripe_currency,
                unit_amount = self.stripe_price,
                interval = self.interval,
                product = self.product_stripe_id,
                metadata = {
                    "subscription_plan_price_id": self.id # type: ignore
                },
                raw=False 
            )
            self.stripe_id = stripe_id
        super().save(*args,**kwargs)
    
        if self.featured and self.subscription :
            qs = SubscriptionPrice.objects.filter(
                subscription = self.subscription,
                interval = self.interval
                ).exclude(id = self.id)
            qs.update(featured = False)

class SubscriptionStatus(models.TextChoices):
            ACTIVE = 'active','Active' 
            TRIALING ='trialing','Trialing'
            INCOMPLETE ='incomplete','Incomplete'
            INCOMPLETE_EXPIRED = 'incomplete_expired', 'Expired'
            PAST_DUE ='past_due', 'Past Due'
            UNPAID = 'unpaid', 'Unpaid'
            CANCELLED = 'canceled', 'Cancelled'
            PAUSED = 'paused' , 'Paused'       
class UserSubscription(models.Model):
 
    # If the user is deleted the subscription will be deleted as well
            
    user = models.OneToOneField(User,on_delete = models.CASCADE)
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL,
    null = True,blank = True)
    active= models.BooleanField(default = True)
    stripe_id = models.CharField(max_length =  120, null = True, blank = True)
    user_cancelled = models.BooleanField(default = False)
    cancel_at_period_end = models.BooleanField(default=False)
    original_period_start = models.DateTimeField(auto_now=False,
    blank = True,null = True)
    current_period_start = models.DateTimeField(auto_now = False,auto_now_add = False,
    blank = True,null = True)
    status = models.CharField(max_length = 20,
        choices = SubscriptionStatus.choices, null = True,blank = True)  
    current_period_end = models.DateTimeField(auto_now = False,auto_now_add = False,
        blank = True,null = True)
    def get_absolute_url(self):
        return reverse("user_subscription")
    
    @property
    def plan_name(self):
        if not self.subscription:
            return None
        return self.subscription.name
    
    
    @property
    def is_active_status(self):
        return self.status in [
            SubscriptionStatus.ACTIVE,
            SubscriptionStatus.TRIALING
            ]
        
    def serialize(self):
        return {
            "plan_name":self.plan_name,
            "status": self.status,
            "current_period_start":self.current_period_start,
            "current_period_end":self.current_period_end
        }
        
    @property
    def billing_cycle_achor(self):
        """
        Delay to start a new subscription in Stripe checkout 
        """
        if not self.current_period_end:
            return None
        return int(self.current_period_end.timestamp())
    
    @property
    def billing_cycle_achor(self):
        """
        Optional delay to start a new subscription in Stripe checkout 
        """
        if not self.current_period_end:
            return None
        return int(self.current_period_end.timestamp())
    
    def save(self,*args,**kwargs):
        super().save(*args,**kwargs)
        
        
def user_post_save(sender,instance,*args,**kwargs):
    user_sub_instance = instance
    user = user_sub_instance.user 
    subscription_obj = user_sub_instance.subscription
    groups_ids = []
    if subscription_obj is not None:
        groups = subscription_obj.groups.all()
        groups_ids = groups.values_list("id",flat = True)
    
    if not ALLOW_COSTUM_GROUPS:   
         user.groups.set(groups_ids)
    else:
        subs_qs = Subscription.objects.filter(active = True).exclude(id = subscription_obj.id) if subscription_obj is not None else Subscription.objects.none()
        subs_groups = subs_qs.values_list("groups__id", flat = True)
        subs_groups_set = set(subs_groups)
        current_groups = user.groups.all().values_list("id",flat = True)
        groups_ids_sets = set(groups_ids) 
        current_groups_set = set(current_groups) - subs_groups_set
        final_group_lists = list(groups_ids_sets | current_groups_set)
        user.groups.set(final_group_lists) #concatenate them in a set 
        
    
post_save.connect(user_post_save,sender = UserSubscription)
    
