                query = """
                    SELECT
                        COALESCE(s.name, 'no_subscription') as subscription_name,
                        COUNT(u.id) as user_count
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    GROUP BY s.name
                """
