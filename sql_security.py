#!/usr/bin/env python3
"""
SQL Security Layer
Provides comprehensive SQL injection prevention
"""

import re
from typing import Any, Dict, List, Optional, Tuple, Union
from enum import Enum
from logger import get_logger

logger = get_logger("sql_security")


class SQLSecurityError(Exception):
    """Exception for SQL security violations"""
    pass


class AllowedTables(Enum):
    """Enum of allowed table names"""
    USERS = "users"
    SUBSCRIPTIONS = "subscriptions"
    PAYMENTS = "payments"
    PROMOCODES = "promocodes"
    USED_PROMOCODES = "used_promocodes"
    REQUISITES_RU = "requisites_ru"
    REQUISITES_ENG = "requisites_eng"
    AUDIT_LOGS = "audit_logs"
    ADMIN_ROLES = "admin_roles"
    AR_INVITE_LINKS = "ar_invite_links"
    USER_PERMISSIONS = "user_permissions"
    USER_SUBSCRIPTIONS = "user_subscriptions"
    SECURITY_EVENTS = "security_events"
    RATE_LIMITS = "rate_limits"
    ARTISTS = "artists"
    PRODUCERS = "producers"
    SUBMISSIONS = "submissions"


class AllowedFields:
    """Allowed fields for each table"""

    USERS = [
        'id', 'telegram_id', 'username', 'nickname', 'lang', 'language_code',
        'subscription_id', 'beats_left', 'loops_left', 'subscription_expiry',
        'notify_limits', 'role', 'created_at', 'updated_at', 'last_activity_at',
        'agreement_accepted', 'phone', 'email', 'is_blocked', 'blocked_reason',
        'referral_code', 'referred_by', 'is_active', 'referred_by_partner_id',
        'partner_payment_split'
    ]

    SUBSCRIPTIONS = [
        'id', 'name', 'name_ru', 'name_en', 'description_ru', 'description_en',
        'price_ru', 'price_en', 'price_xtr', 'duration_days', 'beats_limit',
        'loops_limit', 'is_active', 'created_at', 'updated_at'
    ]

    PAYMENTS = [
        'id', 'user_id', 'subscription_id', 'amount', 'currency', 'status',
        'payment_method', 'transaction_id', 'created_at', 'updated_at',
        'completed_at', 'refunded_at', 'metadata'
    ]

    PROMOCODES = [
        'id', 'code', 'discount_percent', 'discount_amount', 'max_uses',
        'current_uses', 'valid_from', 'valid_until', 'is_active',
        'subscription_id', 'created_by', 'created_at', 'updated_at'
    ]

    ARTISTS = [
        'id', 'name', 'telegram_username', 'reference', 'max_people',
        'subscription_level', 'is_active', 'created_at', 'updated_at',
        'rating', 'rating_updated_at'
    ]

    PRODUCERS = [
        'id', 'name', 'telegram_username', 'reference', 'max_people',
        'subscription_level', 'is_active', 'created_at', 'updated_at',
        'rating', 'rating_updated_at'
    ]

    SUBMISSIONS = [
        'id', 'user_id', 'artist_id', 'producer_id', 'created_at'
    ]


class SQLSecurity:
    """SQL Security validation and sanitization"""

    # Patterns that indicate SQL injection attempts
    DANGEROUS_PATTERNS = [
        r';\s*(DROP|DELETE|TRUNCATE|ALTER|CREATE|REPLACE)',
        r'(UNION\s+SELECT|UNION\s+ALL\s+SELECT)',
        r'(OR\s+1\s*=\s*1|AND\s+1\s*=\s*1)',
        r'(OR\s+[\'\"][\w]*[\'\"]?\s*=\s*[\'\"][\w]*)',
        r'(--|\#|\/\*|\*\/|@@|@)',
        r'(EXEC\s*\(|EXECUTE\s*\()',
        r'(xp_|sp_|fn_)',
        r'(CHAR\s*\(|NCHAR\s*\(|VARCHAR\s*\()',
        r'(sys\.|sysobjects|syscolumns|information_schema)',
        r'(DROP\s+TABLE|DROP\s+DATABASE)',
        r'(INSERT\s+INTO\s+.*VALUES.*\()',
        r'(SCRIPT\s*>|<\/SCRIPT)',
        r'(DECLARE\s+@)',
        r'(CAST\s*\(|CONVERT\s*\()',
        r'(INTO\s+OUTFILE|INTO\s+DUMPFILE)',
        r'(LOAD_FILE\s*\()',
        r'(BENCHMARK\s*\(|SLEEP\s*\()',
        r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]'  # Control characters
    ]

    def __init__(self):
        self.compiled_patterns = [
            re.compile(pattern, re.IGNORECASE | re.MULTILINE)
            for pattern in self.DANGEROUS_PATTERNS
        ]

    def validate_table_name(self, table: str) -> str:
        """Validate and return safe table name"""
        if not table:
            raise SQLSecurityError("Table name cannot be empty")

        # Check if table is in allowed list
        for allowed_table in AllowedTables:
            if table.lower() == allowed_table.value.lower():
                return allowed_table.value

        raise SQLSecurityError(f"Table '{table}' is not allowed")

    def validate_field_name(self, field: str, table: str) -> str:
        """Validate field name for specific table"""
        if not field:
            raise SQLSecurityError("Field name cannot be empty")

        # Remove any whitespace
        field = field.strip()

        # Check for SQL injection patterns in field name
        if self.contains_sql_injection(field):
            raise SQLSecurityError(f"Field name contains dangerous patterns: {field}")

        # Get allowed fields for table
        allowed_fields = self._get_allowed_fields(table)

        # Check if field is allowed
        if field.lower() in [f.lower() for f in allowed_fields]:
            # Return the properly cased field name
            for allowed in allowed_fields:
                if allowed.lower() == field.lower():
                    return allowed

        # Allow aggregate functions on allowed fields
        aggregate_functions = ['COUNT', 'SUM', 'AVG', 'MAX', 'MIN']
        for func in aggregate_functions:
            if field.upper().startswith(f"{func}("):
                # Extract field from function
                inner_field = field[len(func)+1:-1].strip()
                if inner_field == '*' and func == 'COUNT':
                    return field  # COUNT(*) is allowed
                if inner_field.lower() in [f.lower() for f in allowed_fields]:
                    return field

        raise SQLSecurityError(f"Field '{field}' is not allowed for table '{table}'")

    def _get_allowed_fields(self, table: str) -> List[str]:
        """Get allowed fields for a table"""
        table_upper = table.upper()

        if table_upper == 'USERS':
            return AllowedFields.USERS
        elif table_upper == 'SUBSCRIPTIONS':
            return AllowedFields.SUBSCRIPTIONS
        elif table_upper == 'PAYMENTS':
            return AllowedFields.PAYMENTS
        elif table_upper == 'PROMOCODES':
            return AllowedFields.PROMOCODES
        elif table_upper == 'ARTISTS':
            return AllowedFields.ARTISTS
        elif table_upper == 'PRODUCERS':
            return AllowedFields.PRODUCERS
        elif table_upper == 'SUBMISSIONS':
            return AllowedFields.SUBMISSIONS
        else:
            # For other tables, return a basic set
            return ['id', 'created_at', 'updated_at']

    def contains_sql_injection(self, value: str) -> bool:
        """Check if value contains SQL injection patterns"""
        if not isinstance(value, str):
            return False

        value_upper = value.upper()

        # Check against compiled patterns
        for pattern in self.compiled_patterns:
            if pattern.search(value):
                logger.warning(f"SQL injection pattern detected: {pattern.pattern[:50]}")
                return True

        return False

    def sanitize_value(self, value: Any) -> Any:
        """Sanitize a value for SQL query"""
        if value is None:
            return None

        if isinstance(value, str):
            # Check for SQL injection
            if self.contains_sql_injection(value):
                raise SQLSecurityError("Value contains SQL injection patterns")

            # Basic sanitization (the actual escaping should be done by the DB driver)
            return value

        elif isinstance(value, (int, float, bool)):
            return value

        elif isinstance(value, (list, tuple)):
            # Sanitize each element
            return [self.sanitize_value(v) for v in value]

        elif isinstance(value, dict):
            # Sanitize dictionary values
            return {k: self.sanitize_value(v) for k, v in value.items()}

        else:
            # Convert to string and sanitize
            return self.sanitize_value(str(value))

    def validate_query_structure(self, query: str) -> bool:
        """Validate overall query structure"""
        if not query:
            return False

        query_upper = query.upper().strip()

        # Check if query starts with allowed statements
        allowed_starts = ['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'WITH']

        if not any(query_upper.startswith(start) for start in allowed_starts):
            logger.warning(f"Query does not start with allowed statement: {query[:50]}")
            return False

        # Check for multiple statements (semicolon not in string)
        if self._has_multiple_statements(query):
            logger.warning("Query contains multiple statements")
            return False

        return True

    def _has_multiple_statements(self, query: str) -> bool:
        """Check if query has multiple statements"""
        # Simple check - more sophisticated parsing would be needed for production
        in_string = False
        quote_char = None

        for i, char in enumerate(query):
            if char in ["'", '"'] and (i == 0 or query[i-1] != '\\'):
                if not in_string:
                    in_string = True
                    quote_char = char
                elif char == quote_char:
                    in_string = False
                    quote_char = None
            elif char == ';' and not in_string:
                # Check if there's more content after semicolon
                remaining = query[i+1:].strip()
                if remaining and not remaining.startswith('--'):
                    return True

        return False

    def build_safe_update_query(
        self,
        table: str,
        updates: Dict[str, Any],
        where: Dict[str, Any]
    ) -> Tuple[str, List[Any]]:
        """Build a safe UPDATE query"""
        # Validate table
        safe_table = self.validate_table_name(table)

        # Build SET clause
        set_clauses = []
        values = []
        param_count = 1

        for field, value in updates.items():
            safe_field = self.validate_field_name(field, safe_table)
            set_clauses.append(f"{safe_field} = ${param_count}")
            values.append(self.sanitize_value(value))
            param_count += 1

        # Build WHERE clause
        where_clauses = []
        for field, value in where.items():
            safe_field = self.validate_field_name(field, safe_table)
            where_clauses.append(f"{safe_field} = ${param_count}")
            values.append(self.sanitize_value(value))
            param_count += 1

        # Construct query
        query = f"UPDATE {safe_table} SET {', '.join(set_clauses)}"

        if where_clauses:
            query += f" WHERE {' AND '.join(where_clauses)}"
        else:
            raise SQLSecurityError("UPDATE without WHERE clause is not allowed")

        query += " RETURNING *"

        return query, values

    def build_safe_insert_query(
        self,
        table: str,
        data: Dict[str, Any]
    ) -> Tuple[str, List[Any]]:
        """Build a safe INSERT query"""
        # Validate table
        safe_table = self.validate_table_name(table)

        # Build field list and values
        fields = []
        placeholders = []
        values = []

        for i, (field, value) in enumerate(data.items(), 1):
            safe_field = self.validate_field_name(field, safe_table)
            fields.append(safe_field)
            placeholders.append(f"${i}")
            values.append(self.sanitize_value(value))

        # Construct query
        query = f"""
            INSERT INTO {safe_table} ({', '.join(fields)})
            VALUES ({', '.join(placeholders)})
            RETURNING *
        """

        return query, values

    def build_safe_select_query(
        self,
        table: str,
        fields: Optional[List[str]] = None,
        where: Optional[Dict[str, Any]] = None,
        order_by: Optional[str] = None,
        limit: Optional[int] = None
    ) -> Tuple[str, List[Any]]:
        """Build a safe SELECT query"""
        # Validate table
        safe_table = self.validate_table_name(table)

        # Build field list
        if fields:
            safe_fields = [self.validate_field_name(f, safe_table) for f in fields]
            field_list = ', '.join(safe_fields)
        else:
            field_list = '*'

        # Start query
        query = f"SELECT {field_list} FROM {safe_table}"

        # Build WHERE clause
        values = []
        if where:
            where_clauses = []
            for i, (field, value) in enumerate(where.items(), 1):
                safe_field = self.validate_field_name(field, safe_table)

                if value is None:
                    where_clauses.append(f"{safe_field} IS NULL")
                elif isinstance(value, list):
                    # Handle IN clause
                    placeholders = ', '.join([f"${j}" for j in range(i, i + len(value))])
                    where_clauses.append(f"{safe_field} IN ({placeholders})")
                    values.extend([self.sanitize_value(v) for v in value])
                else:
                    where_clauses.append(f"{safe_field} = ${i}")
                    values.append(self.sanitize_value(value))

            if where_clauses:
                query += f" WHERE {' AND '.join(where_clauses)}"

        # Add ORDER BY
        if order_by:
            # Validate order by field
            order_parts = order_by.split()
            if len(order_parts) > 0:
                safe_order_field = self.validate_field_name(order_parts[0], safe_table)
                order_direction = 'ASC'

                if len(order_parts) > 1 and order_parts[1].upper() in ['ASC', 'DESC']:
                    order_direction = order_parts[1].upper()

                query += f" ORDER BY {safe_order_field} {order_direction}"

        # Add LIMIT
        if limit:
            if not isinstance(limit, int) or limit < 1:
                raise SQLSecurityError("Invalid LIMIT value")
            query += f" LIMIT {limit}"

        return query, values


# Global instance
sql_security = SQLSecurity()


# Helper functions for easy use
def validate_and_build_update(
    table: str,
    updates: Dict[str, Any],
    where: Dict[str, Any]
) -> Tuple[str, List[Any]]:
    """Validate and build UPDATE query"""
    return sql_security.build_safe_update_query(table, updates, where)


def validate_and_build_insert(
    table: str,
    data: Dict[str, Any]
) -> Tuple[str, List[Any]]:
    """Validate and build INSERT query"""
    return sql_security.build_safe_insert_query(table, data)


def validate_and_build_select(
    table: str,
    fields: Optional[List[str]] = None,
    where: Optional[Dict[str, Any]] = None,
    order_by: Optional[str] = None,
    limit: Optional[int] = None
) -> Tuple[str, List[Any]]:
    """Validate and build SELECT query"""
    return sql_security.build_safe_select_query(table, fields, where, order_by, limit)


def is_sql_injection(value: str) -> bool:
    """Check if value contains SQL injection patterns"""
    return sql_security.contains_sql_injection(value)


def sanitize_sql_value(value: Any) -> Any:
    """Sanitize a value for SQL"""
    return sql_security.sanitize_value(value)