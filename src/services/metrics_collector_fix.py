# Patch for metrics_collector.py line 117-126
# Remove the WHERE clause to include all users including FREE subscription

OLD_QUERY = '''
                query = """
                    SELECT
                        COALESCE(s.name, '\''no_subscription'\'') as subscription_name,
                        COUNT(u.id) as user_count
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.subscription_id IS NULL
                       OR u.subscription_expiry > NOW()
                    GROUP BY s.name
                """
'''

NEW_QUERY = '''
                query = """
                    SELECT
                        COALESCE(s.name, '\''no_subscription'\'') as subscription_name,
                        COUNT(u.id) as user_count
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    GROUP BY s.name
                """
'''

print('This fix removes the WHERE clause that was filtering out FREE subscription users')
print('The new query will include ALL users regardless of subscription_expiry')
