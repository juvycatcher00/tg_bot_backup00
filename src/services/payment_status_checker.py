#!/usr/bin/env python3
"""
Периодическая проверка статуса платежей Selfwork
Альтернатива webhook - polling статусов
"""

import asyncio
import logging
from datetime import datetime, timedelta
from database_init import get_database
from src.services.selfwork_payment_service import selfwork_service
from aiogram import Bot
from config import config

logger = logging.getLogger(__name__)

async def check_pending_payments():
    """
    Проверяет все pending платежи и обновляет их статус
    """
    db = await get_database()
    bot = Bot(token=config.BOT_TOKEN)
    
    try:
        # Получаем все pending платежи за последние 24 часа
        pending_payments = await db.fetch("""
            SELECT 
                p.*,
                u.telegram_id,
                u.lang,
                s.name_ru,
                s.name_en,
                s.duration_days
            FROM payments p
            JOIN users u ON p.user_id = u.id
            JOIN subscriptions s ON p.subscription_id = s.id
            WHERE p.status = 'pending' 
                AND p.payment_provider = 'selfwork'
                AND p.created_at > NOW() - INTERVAL '24 hours'
        """)
        
        logger.info(f"Checking {len(pending_payments)} pending payments")
        
        for payment in pending_payments:
            try:
                # Пробуем проверить статус через API
                result = await selfwork_service.check_payment_status(payment['external_payment_id'])
                
                if result.get('success') and result.get('status') == 'succeeded':
                    logger.info(f"Payment {payment['external_payment_id']} completed!")
                    
                    # Обновляем статус платежа
                    await db.execute("""
                        UPDATE payments
                        SET status = 'completed',
                            paid_at = NOW()
                        WHERE id = $1
                    """, payment['id'])
                    
                    # Активируем подписку
                    subscription_start = datetime.now()
                    subscription_end = subscription_start + timedelta(days=payment['duration_days'])
                    
                    existing_sub = await db.fetchrow("""
                        SELECT * FROM user_subscriptions
                        WHERE user_id = $1 AND subscription_id = $2 AND is_active = true
                    """, payment['user_id'], payment['subscription_id'])
                    
                    if existing_sub:
                        # Продлеваем существующую
                        current_end = existing_sub['end_date']
                        if current_end > subscription_start:
                            subscription_end = current_end + timedelta(days=payment['duration_days'])
                        
                        await db.execute("""
                            UPDATE user_subscriptions
                            SET end_date = $1, updated_at = NOW()
                            WHERE id = $2
                        """, subscription_end, existing_sub['id'])
                    else:
                        # Создаем новую
                        await db.execute("""
                            INSERT INTO user_subscriptions (
                                user_id, subscription_id, start_date, end_date, is_active
                            ) VALUES ($1, $2, $3, $4, true)
                        """, payment['user_id'], payment['subscription_id'],
                           subscription_start, subscription_end)
                    
                    # Отправляем уведомление пользователю
                    subscription_name = payment['name_ru'] if payment['lang'] == 'ru' else payment['name_en']
                    amount_rub = payment['amount_rub']
                    
                    if payment['lang'] == 'ru':
                        notification_text = f"""
✅ <b>Оплата успешна!</b>

📊 Подписка: {subscription_name}
💰 Сумма: {amount_rub:.2f} ₽
📅 Активна до: {subscription_end.strftime('%d.%m.%Y')}

Спасибо за покупку! Ваша подписка активирована.
"""
                    else:
                        notification_text = f"""
✅ <b>Payment Successful!</b>

📊 Subscription: {subscription_name}
💰 Amount: {amount_rub:.2f} ₽
📅 Active until: {subscription_end.strftime('%Y-%m-%d')}

Thank you for your purchase! Your subscription is now active.
"""
                    
                    await bot.send_message(
                        chat_id=payment['telegram_id'],
                        text=notification_text,
                        parse_mode='HTML'
                    )
                    
                    logger.info(f"Notification sent to user {payment['telegram_id']}")
                    
            except Exception as e:
                logger.error(f"Error checking payment {payment['external_payment_id']}: {e}")
                continue
    
    except Exception as e:
        logger.error(f"Error in payment status checker: {e}")
    finally:
        # RESOURCE CLEANUP FIX #7: Close both database and bot session
        await db.close()
        await bot.session.close()

async def run_checker():
    """
    Запускает проверку каждые 30 секунд
    """
    while True:
        try:
            await check_pending_payments()
        except Exception as e:
            logger.error(f"Checker error: {e}")
        
        await asyncio.sleep(30)  # Проверяем каждые 30 секунд

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_checker())
