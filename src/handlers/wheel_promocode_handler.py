from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from datetime import datetime
import asyncpg

router = Router()

async def apply_wheel_promocode(user_id: int, promo_code: str, db_pool) -> dict:
    """Применить промокод из рулетки"""
    async with db_pool.acquire() as conn:
        promo = await conn.fetchrow("""
            SELECT id, discount_percent, user_id, expires_at
            FROM wheel_promocodes
            WHERE promo_code = $1
        """, promo_code.upper())

        if not promo:
            return {"success": False, "error": "Промокод не найден"}

        if promo['user_id'] is not None:
            return {"success": False, "error": "Промокод уже использован"}

        if promo['expires_at'] < datetime.now():
            return {"success": False, "error": "Промокод истек"}

        await conn.execute("""
            UPDATE wheel_promocodes
            SET user_id = $1, used_at = NOW()
            WHERE id = $2
        """, user_id, promo['id'])

        return {"success": True, "discount": promo['discount_percent']}
