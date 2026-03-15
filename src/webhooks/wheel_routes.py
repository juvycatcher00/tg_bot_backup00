from aiohttp import web
import random, string, json, hashlib, hmac
from urllib.parse import parse_qs
from datetime import datetime, timedelta
from config import config
from logger import get_logger
from database_init import get_database

logger = get_logger(__name__)

sectors = [
    {"index": 0, "name": "Промокод -25%", "type": "promo_25", "weight": 55, "days": 0},
    {"index": 1, "name": "Промокод -40%", "type": "promo_40", "weight": 30, "days": 0},
    {"index": 2, "name": "1 день Unlimited", "type": "unlimited_1day", "weight": 10, "days": 1},
    {"index": 3, "name": "1 неделя Unlimited", "type": "unlimited_1week", "weight": 4.6, "days": 7},
    {"index": 4, "name": "3 месяца Unlimited", "type": "unlimited_3months", "weight": 0.3, "days": 90},
    {"index": 5, "name": "1 год Unlimited", "type": "unlimited_1year", "weight": 0.1, "days": 365}
]

def verify_telegram_webapp(init_data, bot_token):
    logger.info(f"Verifying webapp data, initData length: {len(init_data) if init_data else 0}")
    try:
        parsed = parse_qs(init_data)
        hash_value = parsed.get('hash', [''])[0]
        data_check = []
        for key, value in parsed.items():
            if key != 'hash':
                data_check.append(f"{key}={value[0]}")
        data_check.sort()
        data_check_string = chr(10).join(data_check)
        secret_key = hmac.new("WebAppData".encode(), bot_token.encode(), hashlib.sha256).digest()
        calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if calculated_hash == hash_value:
            logger.info("Hash verification passed")
            user_data = json.loads(parsed.get("user", ["{}"]) [0])
            logger.info(f"User data parsed: {user_data}")
            return user_data
        return None
    except Exception as e:
        logger.error(f"Handle user error: {e}")
        logger.error(f"Wheel auth error: {e}")
        logger.error(f"Wheel auth error: {e}")
        return None

def generate_promo_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))

async def handle_user_request(request):
    try:
        data = await request.json()
        user = verify_telegram_webapp(data.get('initData'), config.BOT_TOKEN)
        logger.info(f"User from verify: {user}")
        if not user:
            return web.json_response({"error": "Auth failed"}, status=401)
        tid = user['id']
        db = await get_database()
        async with db.pool.acquire() as conn:
            crystals = await conn.fetchval("SELECT crystals FROM wheel_crystals WHERE user_id = $1", tid)
            if crystals is None:
                await conn.execute("INSERT INTO wheel_crystals (user_id, crystals) VALUES ($1, 5)", tid)
                crystals = 5
        return web.json_response({"user_id": tid, "crystals": crystals})
    except Exception as e:
        logger.error(f"Handle user error: {e}")
        logger.error(f"Wheel auth error: {e}")
        logger.error(f"Wheel user error: {e}")
        return web.json_response({"error": str(e)}, status=500)

async def handle_spin_request(request):
    try:
        data = await request.json()
        user = verify_telegram_webapp(data.get('initData'), config.BOT_TOKEN)
        logger.info(f"User from verify: {user}")
        if not user:
            return web.json_response({"error": "Auth failed"}, status=401)
        tid = user['id']
        db = await get_database()
        async with db.pool.acquire() as conn:
            crystals = await conn.fetchval("SELECT crystals FROM wheel_crystals WHERE user_id = $1", tid)
            if not crystals or crystals < 1:
                return web.json_response({"error": "Not enough crystals"}, status=400)
            await conn.execute("UPDATE wheel_crystals SET crystals = crystals - 1 WHERE user_id = $1", tid)
            total_weight = sum(s["weight"] for s in sectors)
            rand = random.uniform(0, total_weight)
            current = 0
            selected = sectors[0]
            for sector in sectors:
                current += sector["weight"]
                if rand <= current:
                    selected = sector
                    break
            promo_code = None
            if selected["type"] in ["promo_25", "promo_40"]:
                promo_code = generate_promo_code()
                discount = 25 if selected["type"] == "promo_25" else 40
                await conn.execute("INSERT INTO wheel_promocodes (promo_code, discount_percent, expires_at) VALUES ($1, $2, NOW() + INTERVAL '3 months')", promo_code, discount)
            await conn.execute("INSERT INTO wheel_prizes (user_id, prize_type, prize_name, prize_days, promo_code) VALUES ($1, $2, $3, $4, $5)", tid, selected["type"], selected["name"], selected["days"], promo_code)
        return web.json_response({"success": True, "prize": {"name": selected["name"], "type": selected["type"]}, "sectorIndex": selected["index"], "crystals": crystals - 1})
    except Exception as e:
        logger.error(f"Handle user error: {e}")
        logger.error(f"Wheel auth error: {e}")
        logger.error(f"Wheel spin error: {e}")
        return web.json_response({"error": str(e)}, status=500)

async def handle_history_request(request):
    try:
        data = await request.json()
        user = verify_telegram_webapp(data.get('initData'), config.BOT_TOKEN)
        logger.info(f"User from verify: {user}")
        if not user:
            return web.json_response({"error": "Auth failed"}, status=401)
        tid = user['id']
        db = await get_database()
        async with db.pool.acquire() as conn:
            rows = await conn.fetch("SELECT prize_name as name, prize_type as type, promo_code, created_at as date, is_activated, id, prize_days FROM wheel_prizes WHERE user_id = $1 ORDER BY created_at DESC LIMIT 10", tid)
            history = [dict(row) for row in rows]
            for item in history:
                if item['date']:
                    item['date'] = item['date'].isoformat()
        return web.json_response({"success": True, "history": history})
    except Exception as e:
        logger.error(f"Handle user error: {e}")
        logger.error(f"Wheel auth error: {e}")
        logger.error(f"Wheel history error: {e}")
        return web.json_response({"error": str(e)}, status=500)

async def handle_activate_request(request):
    try:
        data = await request.json()
        user = verify_telegram_webapp(data.get('initData'), config.BOT_TOKEN)
        logger.info(f"User from verify: {user}")
        if not user:
            return web.json_response({"error": "Auth failed"}, status=401)
        tid = user['id']
        prize_id = data.get('prize_id')
        db = await get_database()
        async with db.pool.acquire() as conn:
            prize = await conn.fetchrow("SELECT id, prize_type, prize_days, is_activated FROM wheel_prizes WHERE id = $1 AND user_id = $2", prize_id, tid)
            if not prize:
                return web.json_response({"error": "Prize not found"}, status=404)
            if prize['is_activated']:
                return web.json_response({"error": "Already activated"}, status=400)
            if not prize['prize_type'].startswith('unlimited_'):
                return web.json_response({"error": "Not unlimited prize"}, status=400)
            user_record = await conn.fetchrow("SELECT id FROM users WHERE telegram_id = $1", tid)
            if not user_record:
                return web.json_response({"error": "User not found"}, status=404)
            user_id = user_record['id']
            unlimited_sub = await conn.fetchval("SELECT id FROM subscriptions WHERE name = 'UNLIMITED' LIMIT 1")
            if not unlimited_sub:
                return web.json_response({"error": "UNLIMITED not found"}, status=500)
            expires = datetime.now() + timedelta(days=prize['prize_days'])
            await conn.execute("INSERT INTO user_subscriptions (user_id, subscription_id, expires_at) VALUES ($1, $2, $3) ON CONFLICT (user_id, subscription_id) DO UPDATE SET expires_at = $3", user_id, unlimited_sub, expires)
            await conn.execute("UPDATE wheel_prizes SET is_activated = TRUE, activated_at = NOW() WHERE id = $1", prize_id)
        return web.json_response({"success": True, "message": "Подписка активирована"})
    except Exception as e:
        logger.error(f"Handle user error: {e}")
        logger.error(f"Wheel auth error: {e}")
        logger.error(f"Wheel activate error: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def handle_inventory_request(request):
    """Get user's unused prizes (inventory)"""
    try:
        data = await request.json()
        user = verify_telegram_webapp(data.get('initData'), config.BOT_TOKEN)
        if not user:
            return web.json_response({"error": "Auth failed"}, status=401)
        tid = user['id']
        db = await get_database()
        async with db.pool.acquire() as conn:
            # Get unused prizes (not activated and not expired)
            rows = await conn.fetch("""
                SELECT id, prize_name as name, prize_type as type, promo_code, 
                       created_at, prize_days, created_at + INTERVAL '24 days' as expires_at
                FROM wheel_prizes 
                WHERE user_id = $1 
                  AND is_activated = FALSE
                  AND created_at + INTERVAL '24 days' > NOW()
                ORDER BY created_at DESC
            """, tid)
            items = [dict(row) for row in rows]
            for item in items:
                if item.get('expires_at'):
                    item['expires_at'] = item['expires_at'].isoformat()
                if item.get('created_at'):
                    item['created_at'] = item['created_at'].isoformat()
        return web.json_response({"success": True, "items": items})
    except Exception as e:
        logger.error(f"Inventory error: {e}")
        return web.json_response({"error": str(e)}, status=500)

async def handle_craft_request(request):
    """Execute craft recipe"""
    try:
        data = await request.json()
        user = verify_telegram_webapp(data.get('initData'), config.BOT_TOKEN)
        if not user:
            return web.json_response({"error": "Auth failed"}, status=401)
        tid = user['id']
        recipe_id = data.get('recipe_id')
        item_ids = data.get('item_ids', [])
        
        # Define recipes
        recipes = {
            1: {'input': {'type': 'promo_25', 'count': 2}, 'output': {'type': 'promo_40', 'name': 'Промокод -40%', 'days': 0}},
            2: {'input': {'type': 'promo_25', 'count': 3}, 'output': {'type': 'unlimited_1day', 'name': '1 день Unlimited', 'days': 1}},
            3: {'input': {'type': 'promo_40', 'count': 2}, 'output': {'type': 'unlimited_1day', 'name': '1 день Unlimited', 'days': 1}},
            4: {'input': {'type': 'unlimited_1day', 'count': 3}, 'output': {'type': 'unlimited_1week', 'name': '1 неделя Unlimited', 'days': 7}},
            5: {'input': {'type': 'unlimited_1week', 'count': 3}, 'output': {'type': 'unlimited_3months', 'name': '3 месяца Unlimited', 'days': 90}},
            6: {'input': {'type': 'unlimited_3months', 'count': 2}, 'output': {'type': 'unlimited_1year', 'name': '1 год Unlimited', 'days': 365}}
        }
        
        recipe = recipes.get(recipe_id)
        if not recipe:
            return web.json_response({"error": "Invalid recipe"}, status=400)
        
        if len(item_ids) != recipe['input']['count']:
            return web.json_response({"error": "Invalid item count"}, status=400)
        
        db = await get_database()
        async with db.pool.acquire() as conn:
            # Verify items belong to user and are correct type
            items = await conn.fetch("""
                SELECT id, prize_type FROM wheel_prizes 
                WHERE id = ANY($1) AND user_id = $2 AND is_activated = FALSE
            """, item_ids, tid)
            
            if len(items) != recipe['input']['count']:
                return web.json_response({"error": "Items not found or already used"}, status=400)
            
            for item in items:
                if item['prize_type'] != recipe['input']['type']:
                    return web.json_response({"error": "Wrong item type"}, status=400)
            
            # Delete used items
            await conn.execute("DELETE FROM wheel_prizes WHERE id = ANY($1)", item_ids)
            
            # Create new prize
            promo_code = None
            if recipe['output']['type'].startswith('promo_'):
                import random, string
                promo_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))
                discount = 25 if recipe['output']['type'] == 'promo_25' else 40
                await conn.execute("""
                    INSERT INTO wheel_promocodes (promo_code, discount_percent, expires_at)
                    VALUES ($1, $2, NOW() + INTERVAL '3 months')
                """, promo_code, discount)
            
            await conn.execute("""
                INSERT INTO wheel_prizes (user_id, prize_type, prize_name, prize_days, promo_code, created_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
            """, tid, recipe['output']['type'], recipe['output']['name'], recipe['output']['days'], promo_code)
        
        return web.json_response({"success": True, "message": "Обмен выполнен"})
    except Exception as e:
        logger.error(f"Craft error: {e}")
        return web.json_response({"error": str(e)}, status=500)
async def handle_html(request):
    return web.FileResponse('/opt/telegram_bot/static/wheel.html')

def register_wheel_routes(app, bot):
    app.router.add_post('/api/user', handle_user_request)
    app.router.add_post('/api/spin', handle_spin_request)
    app.router.add_post('/api/history', handle_history_request)
    app.router.add_post('/api/activate', handle_activate_request)
    app.router.add_post("/api/inventory", handle_inventory_request)
    app.router.add_post("/api/craft", handle_craft_request)
    app.router.add_static('/static', '/opt/telegram_bot/static')
    app.router.add_get('/wheel', handle_html)
    logger.info("Wheel routes registered")
