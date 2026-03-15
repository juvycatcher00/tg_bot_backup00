# SOLID Principles Refactoring Guide

This guide shows how to refactor code to follow SOLID principles.

## Quick Reference

| Principle | Violation | Fix |
|-----------|-----------|-----|
| **SRP** | Class does too many things | Split into focused classes |
| **OCP** | Modifying class to add features | Use inheritance/composition |
| **LSP** | Subclass breaks parent contract | Ensure substitutability |
| **ISP** | Large interfaces | Split into smaller interfaces |
| **DIP** | Depend on concrete classes | Depend on abstractions |

---

## 1. Single Responsibility Principle (SRP)

### Before (Violation)
```python
# payment_handlers.py - Handler doing too much
async def confirm_payment(callback: CallbackQuery, db: DatabasePgBouncer):
    payment = await db.get_payment(payment_id)              # DB access
    await db.update_payment_status(payment_id, "completed") # DB access
    subscription = await db.get_subscription(sub_id)        # DB access
    await db.assign_subscription(user_id, sub_id)           # Business logic
    await callback.message.answer("Payment successful!")    # UI
    await notify_admin(payment)                             # Notification
```

### After (SRP Applied)
```python
# payment_handlers.py - Handler only handles HTTP/UI
async def confirm_payment(
    callback: CallbackQuery,
    payment_service: PaymentService  # Injected via middleware
):
    # Handler only orchestrates, delegates business logic
    result = await payment_service.process_successful_payment(payment_id)

    if result['success']:
        await callback.message.answer("Payment successful!")
    else:
        await callback.message.answer(f"Error: {result['error']}")

# payment_service.py - Service handles business logic only
class PaymentService:
    def __init__(self, payment_repo, subscription_repo, notifier):
        self._payments = payment_repo      # DIP: depend on abstraction
        self._subscriptions = subscription_repo
        self._notifier = notifier

    async def process_successful_payment(self, payment_id: int):
        payment = await self._payments.get_by_id(payment_id)
        await self._payments.update_status(payment_id, 'completed')
        await self._subscriptions.assign_to_user(...)
        await self._notifier.notify_payment_success(...)
        return {'success': True}
```

---

## 2. Dependency Inversion Principle (DIP)

### Before (Violation)
```python
# service.py - Depends on concrete implementation
from database_postgresql_pgbouncer import get_database

class PaymentStatusChecker:
    async def check_payments(self):
        db = await get_database()  # Direct dependency on concrete class
        payments = await db.fetch("SELECT * FROM payments WHERE status = 'pending'")
```

### After (DIP Applied)
```python
# interfaces.py - Define abstraction
class IPaymentRepository(Protocol):
    async def get_pending(self) -> List[Dict]: ...
    async def update_status(self, payment_id: int, status: str) -> bool: ...

# service.py - Depend on abstraction
class PaymentStatusChecker:
    def __init__(self, payment_repo: IPaymentRepository):  # Inject dependency
        self._payments = payment_repo

    async def check_payments(self):
        payments = await self._payments.get_pending()  # Use abstraction
```

---

## 3. Handler Refactoring Pattern

### Step 1: Identify Responsibilities
```python
# Original handler with multiple responsibilities:
async def handle_subscription_purchase(callback, db):
    # 1. Validation (should be in validator)
    user = await db.get_user(callback.from_user.id)
    if not user:
        return await callback.answer("User not found")

    # 2. Business logic (should be in service)
    subscription = await db.get_subscription(sub_id)
    can_purchase = check_can_purchase(user, subscription)

    # 3. Payment creation (should be in payment service)
    payment_id = await db.create_payment(user['id'], sub_id, 'card')

    # 4. UI response (only this should be in handler)
    await callback.message.edit_text(f"Payment created: {payment_id}")
```

### Step 2: Extract Services
```python
# subscription_service.py
class SubscriptionService:
    async def can_user_purchase(self, user_id, subscription_id) -> tuple:
        """Returns (can_purchase, reason)"""
        ...

# payment_service.py
class PaymentService:
    async def create_payment(self, user_id, subscription_id, method) -> Dict:
        """Returns payment info"""
        ...
```

### Step 3: Refactor Handler
```python
# handlers/subscription.py - Clean handler
async def handle_subscription_purchase(
    callback: CallbackQuery,
    user: Dict,                           # Prefetched by middleware
    subscription_service: SubscriptionService,  # Injected
    payment_service: PaymentService             # Injected
):
    # Validate (delegated to service)
    can_purchase, reason = await subscription_service.can_user_purchase(
        user['id'], subscription_id
    )
    if not can_purchase:
        return await callback.answer(reason)

    # Create payment (delegated to service)
    result = await payment_service.create_payment(
        user['id'], subscription_id, 'card'
    )

    # UI only (handler's single responsibility)
    if result['success']:
        await callback.message.edit_text(f"Payment: {result['payment_id']}")
    else:
        await callback.message.edit_text(f"Error: {result['error']}")
```

---

## 4. Large File Splitting Pattern

### Before: subscription_handlers.py (1657 lines)
```
subscription_handlers.py
├── Subscription selection (200 lines)
├── Payment method selection (150 lines)
├── Promocode handling (180 lines)
├── Discount calculation (100 lines)
├── Payment confirmation (200 lines)
├── Stars payment (150 lines)
├── Crypto payment (150 lines)
├── ... more mixed concerns
```

### After: Split by Feature
```
src/handlers/subscription/
├── __init__.py              # Router registration
├── selection.py             # Subscription selection UI
├── payment_method.py        # Payment method selection
├── promocode.py             # Promocode entry/validation
├── confirmation.py          # Payment confirmation flow
├── stars.py                 # Telegram Stars payment
├── crypto.py                # Crypto payment flow
└── utils.py                 # Shared utilities
```

---

## 5. Middleware-Based Dependency Injection

### Setup (main.py)
```python
from src.middleware.database_middleware import DatabaseMiddleware, set_database_instance
from src.services.payment_service import PaymentService

async def setup_bot():
    db = await get_database()
    set_database_instance(db)

    # Register services
    payment_service = PaymentService(db.payments, db.subscriptions)

    # Middleware injects dependencies
    dp.message.middleware(DatabaseMiddleware(db))
```

### Handler Usage
```python
# Handler receives dependencies via parameters
async def my_handler(
    message: Message,
    db: DatabasePgBouncer,           # Injected by DatabaseMiddleware
    users: UserRepository,            # Injected by DatabaseMiddleware
    user: Dict,                       # Prefetched by UserPrefetchMiddleware
    user_lang: str                    # Prefetched by UserPrefetchMiddleware
):
    # All dependencies available, no imports needed
    await users.update(message.from_user.id, last_active=datetime.now())
```

---

## 6. Testing Benefits

### Before (Hard to Test)
```python
# Cannot mock database - it's imported directly
async def test_payment_handler():
    # How to mock get_database()? It's imported inside function
    result = await confirm_payment(mock_callback)
```

### After (Easy to Test)
```python
async def test_payment_handler():
    # Create mock repository
    mock_payments = Mock(spec=IPaymentRepository)
    mock_payments.get_by_id.return_value = {'id': 1, 'status': 'pending'}

    # Inject mock
    service = PaymentService(payment_repo=mock_payments, ...)

    # Test with mock
    result = await service.process_successful_payment(1)

    # Verify
    mock_payments.update_status.assert_called_with(1, 'completed')
```

---

## Migration Checklist

- [ ] Create interfaces in `src/core/interfaces.py`
- [ ] Create repositories in `src/repositories/`
- [ ] Update `DatabasePgBouncer` to expose repositories
- [ ] Create service layer in `src/services/`
- [ ] Add `DatabaseMiddleware` to middleware stack
- [ ] Refactor handlers to receive dependencies via parameters
- [ ] Split large handler files by feature
- [ ] Add unit tests for services with mocked repositories
