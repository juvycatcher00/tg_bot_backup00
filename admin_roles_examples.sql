-- Примеры работы с админскими ролями в базе данных

-- 1. Просмотр всех админских ролей
SELECT * FROM admin_roles ORDER BY level;

-- 2. Просмотр пользователей с их админскими ролями
SELECT 
    u.id,
    u.telegram_id,
    u.username,
    u.nickname,
    ar.name_ru as role_name,
    ar.level as role_level,
    ar.permissions
FROM users u
LEFT JOIN admin_roles ar ON u.admin_role_id = ar.id
ORDER BY ar.level DESC, u.created_at;

-- 3. Добавление новой админской роли
INSERT INTO admin_roles (name_ru, name_en, description_ru, description_en, permissions, level) 
VALUES ('Технический специалист', 'Technical Specialist', 'Техническая поддержка', 'Technical support', 'read,write,tech', 2);

-- 4. Назначение админской роли пользователю
UPDATE users SET admin_role_id = 3 WHERE telegram_id = 123456789;

-- 5. Поиск пользователей по уровню доступа
SELECT 
    u.username,
    u.nickname,
    ar.name_ru as role_name,
    ar.permissions
FROM users u
JOIN admin_roles ar ON u.admin_role_id = ar.id
WHERE ar.level >= 3;  -- Администраторы и выше

-- 6. Поиск пользователей с определенными правами
SELECT 
    u.username,
    u.nickname,
    ar.name_ru as role_name,
    ar.permissions
FROM users u
JOIN admin_roles ar ON u.admin_role_id = ar.id
WHERE ar.permissions LIKE '%admin%';

-- 7. Создание пользователя с админской ролью
INSERT INTO users (telegram_id, username, nickname, admin_role_id) 
VALUES (987654321, 'admin_user', 'Админ', 3);

-- 8. Изменение прав доступа для роли
UPDATE admin_roles 
SET permissions = 'read,write,delete,admin,moderate' 
WHERE id = 2;

-- 9. Удаление админской роли (только если нет пользователей с этой ролью)
DELETE FROM admin_roles WHERE id = 5;

-- 10. Статистика по ролям
SELECT 
    ar.name_ru as role_name,
    ar.level,
    COUNT(u.id) as user_count
FROM admin_roles ar
LEFT JOIN users u ON ar.id = u.admin_role_id
GROUP BY ar.id, ar.name_ru, ar.level
ORDER BY ar.level;

-- 11. Проверка прав пользователя
SELECT 
    u.username,
    ar.permissions,
    CASE 
        WHEN ar.level >= 4 THEN 'Супер-админ'
        WHEN ar.level >= 3 THEN 'Администратор'
        WHEN ar.level >= 2 THEN 'Модератор'
        ELSE 'Пользователь'
    END as access_level
FROM users u
LEFT JOIN admin_roles ar ON u.admin_role_id = ar.id
WHERE u.telegram_id = 123456789;

-- 12. Создание временной роли для мероприятия
INSERT INTO admin_roles (name_ru, name_en, description_ru, description_en, permissions, level) 
VALUES ('Организатор мероприятия', 'Event Organizer', 'Временная роль для проведения мероприятия', 'Temporary role for event organization', 'read,write,moderate', 2);

-- 13. Массовое назначение роли группе пользователей
UPDATE users 
SET admin_role_id = 2 
WHERE telegram_id IN (111111111, 222222222, 333333333);

-- 14. Резервное копирование ролей
CREATE TABLE admin_roles_backup AS SELECT * FROM admin_roles;

-- 15. Восстановление ролей из резервной копии
-- INSERT INTO admin_roles SELECT * FROM admin_roles_backup;

