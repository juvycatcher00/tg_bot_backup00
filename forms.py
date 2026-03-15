from aiogram.fsm.state import State, StatesGroup


class RegistrationForm(StatesGroup):
    """Registration form states"""
    language = State()
    agreement = State()
    channel_subscription = State()  # Waiting for channel subscription
    waiting_nickname = State()
    # Note: waiting_continue was removed as unused


class SendFileForm(StatesGroup):
    """Send file form states"""
    select_type = State()  # beats or loops
    instruction = State()
    select_artist_category = State()  # New state for artist category selection
    select_artist_producer = State()
    show_info = State()  # New state for showing artist/producer info
    format_guide = State()  # File format guide before upload
    partner_ad = State()  # Partner advertisement for FREE users
    file = State()


class PaymentForm(StatesGroup):
    """Payment form states"""
    select_subscription = State()
    subscription_selection = State()  # New state for subscription selection
    confirm_downgrade = State()  # New state for downgrade confirmation
    payment_method = State()
    screenshot = State()
    enter_promocode = State()
    # Stars payment states
    select_stars_payment = State()
    stars_payment_promocode = State()
    stars_payment_invoice = State()
    # Yearly subscription promocode
    enter_yearly_promocode = State()


class AdminForm(StatesGroup):
    """Admin form states"""
    # User management
    assign_subscription_user_id = State()
    assign_subscription_id = State()
    add_limits_user_id = State()
    add_limits_beats = State()
    add_limits_loops = State()
    
    # Content management
    add_artist_name = State()
    add_producer_name = State()
    
    # Subscription management
    edit_subscription_id = State()
    edit_subscription_field = State()
    edit_subscription_value = State()
    edit_subscription_name_ru = State()
    edit_subscription_name_en = State()
    edit_subscription_description_ru = State()
    edit_subscription_description_en = State()
    edit_subscription_price_ru = State()
    edit_subscription_price_en = State()
    edit_subscription_limits_id = State()
    edit_subscription_limits_values = State()
    
    # Requisites management
    edit_requisites_type = State()  # ru or eng
    edit_ru_card_number = State()
    edit_ru_cardholder = State()
    edit_ru_bank = State()
    edit_eng_paypal = State()
    edit_eng_stripe = State()
    edit_eng_cashapp = State()
    edit_eng_apple_pay = State()
    
    # Promocodes management
    create_promocode = State()
    create_promocode_discount = State()
    create_promocode_expires_at = State()
    create_promocode_max_uses = State()
    create_promocode_subscription = State()
    create_short_promocode = State()
    create_short_promocode_discount = State()
    create_short_promocode_duration = State()
    create_short_promocode_max_uses = State()
    create_short_promocode_subscription = State()
    
    # Stars prices management
    edit_stars_prices = State()
    edit_stars_price_subscription = State()
    edit_stars_price_value = State()
    
    # Admin role management
    waiting_for_admin_role = State()
    waiting_for_admin_role_edit = State()
    waiting_for_admin_role_delete = State()
    waiting_for_admin_telegram_id = State()
    waiting_for_admin_username = State()
    waiting_for_admin_nickname = State()
    waiting_for_admin_role_selection = State()
    waiting_for_admin_removal_telegram_id = State()
    add_by_telegram_id = State()
    remove_by_telegram_id = State()
    
    # Legacy states for backward compatibility
    waiting_for_telegram_id = State()
    waiting_for_username = State()
    waiting_for_nickname = State()
    waiting_for_subscription_id = State()
    waiting_for_beats = State()
    waiting_for_loops = State()
    waiting_for_promocode = State()
    waiting_for_discount = State()
    waiting_for_duration = State()
    waiting_for_max_uses = State()
    waiting_for_subscription = State()
    waiting_for_expiry = State()
    waiting_for_card_number = State()
    waiting_for_cardholder = State()
    waiting_for_bank = State()
    waiting_for_paypal = State()
    waiting_for_stripe = State()
    waiting_for_artist_name = State()
    waiting_for_producer_name = State()
    waiting_for_artist_edit = State()
    waiting_for_producer_edit = State()
    waiting_for_artist_delete = State()
    waiting_for_producer_delete = State()
    waiting_for_requisite_edit = State()
    waiting_for_requisite_delete = State()
    waiting_for_promocode_edit = State()
    waiting_for_promocode_delete = State()
    waiting_for_user_limits = State()
    waiting_for_user_subscription = State()
    waiting_for_user_delete = State()
    waiting_for_user_edit = State()
    waiting_for_user_role = State()
    waiting_for_user_role_edit = State()
    waiting_for_user_role_delete = State()


class SettingsForm(StatesGroup):
    """Settings form states"""
    change_language = State()