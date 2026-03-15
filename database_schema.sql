--
-- PostgreSQL database dump
--

\restrict Lc7sxU1BUm8JUYRJe0x2fA5j1fsMniQxF03QaGntBqoYBmg41kQRaCePXwndr76

-- Dumped from database version 16.10 (Homebrew)
-- Dumped by pg_dump version 16.10 (Homebrew)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: refresh_user_limits_view(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.refresh_user_limits_view() RETURNS void
    LANGUAGE plpgsql
    AS $$
BEGIN
    -- Use CONCURRENTLY to avoid locking the view during refresh
    -- This allows reads to continue while refresh is in progress
    REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view;
END;
$$;


--
-- Name: update_updated_at_column(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.update_updated_at_column() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: admin_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.admin_actions (
    id integer NOT NULL,
    admin_id integer NOT NULL,
    action character varying(255) NOT NULL,
    details jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: admin_actions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.admin_actions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: admin_actions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.admin_actions_id_seq OWNED BY public.admin_actions.id;


--
-- Name: admin_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.admin_permissions (
    id integer NOT NULL,
    admin_id integer,
    can_manage_subscriptions boolean DEFAULT false,
    can_manage_users boolean DEFAULT false,
    can_manage_promocodes boolean DEFAULT false,
    can_manage_content boolean DEFAULT false,
    can_view_users boolean DEFAULT false,
    can_manage_requisites boolean DEFAULT false,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: admin_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.admin_permissions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: admin_permissions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.admin_permissions_id_seq OWNED BY public.admin_permissions.id;


--
-- Name: admin_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.admin_roles (
    id integer NOT NULL,
    telegram_id bigint NOT NULL,
    username text,
    nickname text NOT NULL,
    role text NOT NULL,
    added_by integer,
    added_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    is_active boolean DEFAULT true,
    CONSTRAINT admin_roles_role_check CHECK ((role = ANY (ARRAY['admin'::text, 'moderator'::text, 'super_admin'::text])))
);


--
-- Name: admin_roles_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.admin_roles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: admin_roles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.admin_roles_id_seq OWNED BY public.admin_roles.id;


--
-- Name: admins; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.admins (
    id integer NOT NULL,
    telegram_id bigint NOT NULL,
    username character varying(255),
    role character varying(50) DEFAULT 'moderator'::character varying,
    is_active boolean DEFAULT true,
    email character varying(255),
    password_hash character varying(255),
    totp_secret character varying(255),
    two_factor_enabled boolean DEFAULT false,
    last_login timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone
);


--
-- Name: admins_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.admins_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: admins_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.admins_id_seq OWNED BY public.admins.id;


--
-- Name: ar_invite_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ar_invite_links (
    id integer NOT NULL,
    user_id integer,
    invite_code text NOT NULL,
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    expires_at timestamp without time zone
);


--
-- Name: ar_invite_links_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ar_invite_links_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ar_invite_links_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ar_invite_links_id_seq OWNED BY public.ar_invite_links.id;


--
-- Name: artists; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.artists (
    id integer NOT NULL,
    name text NOT NULL,
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    reference text,
    max_people integer DEFAULT 1,
    category character varying(20) DEFAULT 'UNDERGROUND'::character varying
);


--
-- Name: artists_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.artists_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: artists_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.artists_id_seq OWNED BY public.artists.id;


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    id integer NOT NULL,
    user_id bigint,
    action character varying(255),
    details text,
    "timestamp" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    ip_address character varying(45),
    user_agent text,
    entity_type character varying(50),
    entity_id integer,
    old_value jsonb,
    new_value jsonb,
    result character varying(50),
    error_message text
);


--
-- Name: audit_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: audit_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_logs_id_seq OWNED BY public.audit_logs.id;


--
-- Name: backup_codes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.backup_codes (
    id integer NOT NULL,
    admin_id integer,
    code character varying(50),
    used boolean DEFAULT false,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: backup_codes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.backup_codes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: backup_codes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.backup_codes_id_seq OWNED BY public.backup_codes.id;


--
-- Name: favorite_artists; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.favorite_artists (
    id integer NOT NULL,
    user_id integer,
    artist_id integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: TABLE favorite_artists; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.favorite_artists IS 'Stores user favorite artists';


--
-- Name: favorite_artists_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.favorite_artists_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: favorite_artists_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.favorite_artists_id_seq OWNED BY public.favorite_artists.id;


--
-- Name: favorite_producers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.favorite_producers (
    id integer NOT NULL,
    user_id integer,
    producer_id integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: TABLE favorite_producers; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.favorite_producers IS 'Stores user favorite producers';


--
-- Name: favorite_producers_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.favorite_producers_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: favorite_producers_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.favorite_producers_id_seq OWNED BY public.favorite_producers.id;


--
-- Name: login_attempts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.login_attempts (
    id integer NOT NULL,
    email character varying(255),
    ip_address character varying(45),
    success boolean,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: login_attempts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.login_attempts_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: login_attempts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.login_attempts_id_seq OWNED BY public.login_attempts.id;


--
-- Name: payments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.payments (
    id integer NOT NULL,
    user_id integer,
    subscription_id integer,
    method text NOT NULL,
    screenshot_file_id text,
    status text DEFAULT 'pending'::text,
    "timestamp" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    promocode text,
    is_extension boolean DEFAULT false,
    user_subscription_id integer,
    promocode_id integer,
    refund_status character varying(50),
    refund_amount numeric(10,2),
    notes text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    payment_status character varying(50)
);


--
-- Name: payments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.payments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: payments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.payments_id_seq OWNED BY public.payments.id;


--
-- Name: producers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.producers (
    id integer NOT NULL,
    name text NOT NULL,
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    reference text,
    max_people integer DEFAULT 1
);


--
-- Name: producers_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.producers_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: producers_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.producers_id_seq OWNED BY public.producers.id;


--
-- Name: promocodes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.promocodes (
    id integer NOT NULL,
    code text NOT NULL,
    discount_percent integer NOT NULL,
    max_uses integer DEFAULT 1,
    current_uses integer DEFAULT 0,
    is_active boolean DEFAULT true,
    expires_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    used_count integer DEFAULT 0
);


--
-- Name: promocodes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.promocodes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: promocodes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.promocodes_id_seq OWNED BY public.promocodes.id;


--
-- Name: requisites_eng; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.requisites_eng (
    id integer NOT NULL,
    paypal_email text NOT NULL,
    stripe_link text NOT NULL,
    cashapp_username text,
    apple_pay_info text,
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    cashapp_id text
);


--
-- Name: requisites_eng_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.requisites_eng_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: requisites_eng_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.requisites_eng_id_seq OWNED BY public.requisites_eng.id;


--
-- Name: requisites_ru; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.requisites_ru (
    id integer NOT NULL,
    bank_name text NOT NULL,
    card_number text NOT NULL,
    account_name text NOT NULL,
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: requisites_ru_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.requisites_ru_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: requisites_ru_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.requisites_ru_id_seq OWNED BY public.requisites_ru.id;


--
-- Name: sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sessions (
    id integer NOT NULL,
    session_id character varying(255) NOT NULL,
    admin_id integer,
    ip_address character varying(45),
    user_agent text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    expires_at timestamp without time zone,
    is_active boolean DEFAULT true
);


--
-- Name: sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.sessions_id_seq OWNED BY public.sessions.id;


--
-- Name: subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subscriptions (
    id integer NOT NULL,
    name_ru text NOT NULL,
    name_en text NOT NULL,
    description_ru text,
    description_en text,
    price numeric(10,2) NOT NULL,
    price_ru numeric(10,2),
    price_en numeric(10,2),
    price_xtr integer DEFAULT 0,
    duration_days integer NOT NULL,
    beats_limit integer DEFAULT 0,
    loops_limit integer DEFAULT 0,
    features_ru text[],
    features_en text[],
    is_active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    name character varying(255)
);


--
-- Name: subscriptions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.subscriptions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: subscriptions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.subscriptions_id_seq OWNED BY public.subscriptions.id;


--
-- Name: used_promocodes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.used_promocodes (
    id integer NOT NULL,
    promocode_id integer,
    user_id integer,
    used_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: used_promocodes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.used_promocodes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: used_promocodes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.used_promocodes_id_seq OWNED BY public.used_promocodes.id;


--
-- Name: user_agreements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_agreements (
    id integer NOT NULL,
    user_id integer,
    accepted_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    language text NOT NULL
);


--
-- Name: user_agreements_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_agreements_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_agreements_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_agreements_id_seq OWNED BY public.user_agreements.id;


--
-- Name: user_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_files (
    id integer NOT NULL,
    user_id integer,
    file_id text NOT NULL,
    file_name text NOT NULL,
    file_size integer,
    file_type text,
    upload_date timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    is_processed boolean DEFAULT false,
    artist_producer_name text
)
WITH (autovacuum_vacuum_scale_factor='0.1');


--
-- Name: TABLE user_files; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.user_files IS 'Stores user uploaded files with deduplication';


--
-- Name: user_files_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_files_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_files_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_files_id_seq OWNED BY public.user_files.id;


--
-- Name: user_subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_subscriptions (
    id integer NOT NULL,
    user_id integer,
    subscription_id integer,
    bits_used integer DEFAULT 0,
    loops_used integer DEFAULT 0,
    expires_at timestamp without time zone,
    auto_renew boolean DEFAULT false,
    created_by integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT check_positive_usage CHECK (((bits_used >= 0) AND (loops_used >= 0)))
)
WITH (autovacuum_analyze_scale_factor='0.05');


--
-- Name: TABLE user_subscriptions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.user_subscriptions IS 'Tracks user subscription usage with concurrency control';


--
-- Name: COLUMN user_subscriptions.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_subscriptions.updated_at IS 'Timestamp of last modification';


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id integer NOT NULL,
    telegram_id bigint NOT NULL,
    username text,
    nickname text NOT NULL,
    lang text DEFAULT 'ru'::text,
    subscription_id integer DEFAULT 1,
    subscription_expiry timestamp without time zone,
    notify_limits boolean DEFAULT true,
    role text DEFAULT 'user'::text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    last_activity_at timestamp without time zone,
    agreement_accepted boolean DEFAULT false,
    phone character varying(20),
    email character varying(255),
    language_code character varying(10) DEFAULT 'ru'::character varying,
    is_blocked boolean DEFAULT false,
    blocked_reason text,
    referral_code character varying(50),
    referred_by integer,
    is_active boolean DEFAULT true
)
WITH (autovacuum_analyze_scale_factor='0.05');


--
-- Name: TABLE users; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.users IS 'User profiles - limits are now tracked in user_subscriptions';


--
-- Name: user_limits_view; Type: MATERIALIZED VIEW; Schema: public; Owner: -
--

CREATE MATERIALIZED VIEW public.user_limits_view AS
 SELECT u.id AS user_id,
    u.telegram_id,
    u.nickname,
    u.lang AS language,
    u.is_active,
    u.created_at AS registration_date,
    u.last_activity_at,
    u.subscription_id,
    s.name AS subscription_name,
    s.beats_limit,
    s.loops_limit,
    GREATEST((0)::bigint, (s.beats_limit - COALESCE(( SELECT sum(us.bits_used) AS sum
           FROM public.user_subscriptions us
          WHERE ((us.user_id = u.id) AND (us.subscription_id = s.id) AND ((us.expires_at IS NULL) OR (us.expires_at > now())))), (0)::bigint))) AS beats_left,
    GREATEST((0)::bigint, (s.loops_limit - COALESCE(( SELECT sum(us.loops_used) AS sum
           FROM public.user_subscriptions us
          WHERE ((us.user_id = u.id) AND (us.subscription_id = s.id) AND ((us.expires_at IS NULL) OR (us.expires_at > now())))), (0)::bigint))) AS loops_left,
    COALESCE(( SELECT sum(us.bits_used) AS sum
           FROM public.user_subscriptions us
          WHERE ((us.user_id = u.id) AND ((us.expires_at IS NULL) OR (us.expires_at > now())))), (0)::bigint) AS total_beats_used,
    COALESCE(( SELECT sum(us.loops_used) AS sum
           FROM public.user_subscriptions us
          WHERE ((us.user_id = u.id) AND ((us.expires_at IS NULL) OR (us.expires_at > now())))), (0)::bigint) AS total_loops_used,
    COALESCE(( SELECT count(*) AS count
           FROM public.user_files uf
          WHERE (uf.user_id = u.id)), (0)::bigint) AS file_count,
    COALESCE(( SELECT max(uf.upload_date) AS max
           FROM public.user_files uf
          WHERE (uf.user_id = u.id)), u.created_at) AS last_upload_date
   FROM (public.users u
     LEFT JOIN public.subscriptions s ON ((u.subscription_id = s.id)))
  WITH NO DATA;


--
-- Name: MATERIALIZED VIEW user_limits_view; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON MATERIALIZED VIEW public.user_limits_view IS 'Optimized view for user limits and statistics to avoid N+1 queries.
Refreshed every 5 minutes via scheduled task.';


--
-- Name: user_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_permissions (
    id integer NOT NULL,
    user_id integer,
    ar_access boolean DEFAULT false,
    special_features jsonb,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone
);


--
-- Name: user_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_permissions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_permissions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_permissions_id_seq OWNED BY public.user_permissions.id;


--
-- Name: user_subscriptions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_subscriptions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_subscriptions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_subscriptions_id_seq OWNED BY public.user_subscriptions.id;


--
-- Name: users_backup_limits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users_backup_limits (
    telegram_id bigint,
    beats_left integer,
    loops_left integer,
    updated_at timestamp without time zone
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: admin_actions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_actions ALTER COLUMN id SET DEFAULT nextval('public.admin_actions_id_seq'::regclass);


--
-- Name: admin_permissions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_permissions ALTER COLUMN id SET DEFAULT nextval('public.admin_permissions_id_seq'::regclass);


--
-- Name: admin_roles id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_roles ALTER COLUMN id SET DEFAULT nextval('public.admin_roles_id_seq'::regclass);


--
-- Name: admins id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admins ALTER COLUMN id SET DEFAULT nextval('public.admins_id_seq'::regclass);


--
-- Name: ar_invite_links id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ar_invite_links ALTER COLUMN id SET DEFAULT nextval('public.ar_invite_links_id_seq'::regclass);


--
-- Name: artists id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.artists ALTER COLUMN id SET DEFAULT nextval('public.artists_id_seq'::regclass);


--
-- Name: audit_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs ALTER COLUMN id SET DEFAULT nextval('public.audit_logs_id_seq'::regclass);


--
-- Name: backup_codes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backup_codes ALTER COLUMN id SET DEFAULT nextval('public.backup_codes_id_seq'::regclass);


--
-- Name: favorite_artists id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_artists ALTER COLUMN id SET DEFAULT nextval('public.favorite_artists_id_seq'::regclass);


--
-- Name: favorite_producers id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_producers ALTER COLUMN id SET DEFAULT nextval('public.favorite_producers_id_seq'::regclass);


--
-- Name: login_attempts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.login_attempts ALTER COLUMN id SET DEFAULT nextval('public.login_attempts_id_seq'::regclass);


--
-- Name: payments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments ALTER COLUMN id SET DEFAULT nextval('public.payments_id_seq'::regclass);


--
-- Name: producers id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.producers ALTER COLUMN id SET DEFAULT nextval('public.producers_id_seq'::regclass);


--
-- Name: promocodes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.promocodes ALTER COLUMN id SET DEFAULT nextval('public.promocodes_id_seq'::regclass);


--
-- Name: requisites_eng id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.requisites_eng ALTER COLUMN id SET DEFAULT nextval('public.requisites_eng_id_seq'::regclass);


--
-- Name: requisites_ru id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.requisites_ru ALTER COLUMN id SET DEFAULT nextval('public.requisites_ru_id_seq'::regclass);


--
-- Name: sessions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sessions ALTER COLUMN id SET DEFAULT nextval('public.sessions_id_seq'::regclass);


--
-- Name: subscriptions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions ALTER COLUMN id SET DEFAULT nextval('public.subscriptions_id_seq'::regclass);


--
-- Name: used_promocodes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.used_promocodes ALTER COLUMN id SET DEFAULT nextval('public.used_promocodes_id_seq'::regclass);


--
-- Name: user_agreements id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_agreements ALTER COLUMN id SET DEFAULT nextval('public.user_agreements_id_seq'::regclass);


--
-- Name: user_files id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_files ALTER COLUMN id SET DEFAULT nextval('public.user_files_id_seq'::regclass);


--
-- Name: user_permissions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_permissions ALTER COLUMN id SET DEFAULT nextval('public.user_permissions_id_seq'::regclass);


--
-- Name: user_subscriptions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_subscriptions ALTER COLUMN id SET DEFAULT nextval('public.user_subscriptions_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: admin_actions admin_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_actions
    ADD CONSTRAINT admin_actions_pkey PRIMARY KEY (id);


--
-- Name: admin_permissions admin_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_permissions
    ADD CONSTRAINT admin_permissions_pkey PRIMARY KEY (id);


--
-- Name: admin_roles admin_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_roles
    ADD CONSTRAINT admin_roles_pkey PRIMARY KEY (id);


--
-- Name: admin_roles admin_roles_telegram_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_roles
    ADD CONSTRAINT admin_roles_telegram_id_key UNIQUE (telegram_id);


--
-- Name: admins admins_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admins
    ADD CONSTRAINT admins_email_key UNIQUE (email);


--
-- Name: admins admins_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admins
    ADD CONSTRAINT admins_pkey PRIMARY KEY (id);


--
-- Name: admins admins_telegram_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admins
    ADD CONSTRAINT admins_telegram_id_key UNIQUE (telegram_id);


--
-- Name: ar_invite_links ar_invite_links_invite_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ar_invite_links
    ADD CONSTRAINT ar_invite_links_invite_code_key UNIQUE (invite_code);


--
-- Name: ar_invite_links ar_invite_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ar_invite_links
    ADD CONSTRAINT ar_invite_links_pkey PRIMARY KEY (id);


--
-- Name: artists artists_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.artists
    ADD CONSTRAINT artists_pkey PRIMARY KEY (id);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: backup_codes backup_codes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backup_codes
    ADD CONSTRAINT backup_codes_pkey PRIMARY KEY (id);


--
-- Name: favorite_artists favorite_artists_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_artists
    ADD CONSTRAINT favorite_artists_pkey PRIMARY KEY (id);


--
-- Name: favorite_artists favorite_artists_user_id_artist_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_artists
    ADD CONSTRAINT favorite_artists_user_id_artist_id_key UNIQUE (user_id, artist_id);


--
-- Name: favorite_producers favorite_producers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_producers
    ADD CONSTRAINT favorite_producers_pkey PRIMARY KEY (id);


--
-- Name: favorite_producers favorite_producers_user_id_producer_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_producers
    ADD CONSTRAINT favorite_producers_user_id_producer_id_key UNIQUE (user_id, producer_id);


--
-- Name: login_attempts login_attempts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.login_attempts
    ADD CONSTRAINT login_attempts_pkey PRIMARY KEY (id);


--
-- Name: payments payments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_pkey PRIMARY KEY (id);


--
-- Name: producers producers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.producers
    ADD CONSTRAINT producers_pkey PRIMARY KEY (id);


--
-- Name: promocodes promocodes_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.promocodes
    ADD CONSTRAINT promocodes_code_key UNIQUE (code);


--
-- Name: promocodes promocodes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.promocodes
    ADD CONSTRAINT promocodes_pkey PRIMARY KEY (id);


--
-- Name: requisites_eng requisites_eng_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.requisites_eng
    ADD CONSTRAINT requisites_eng_pkey PRIMARY KEY (id);


--
-- Name: requisites_ru requisites_ru_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.requisites_ru
    ADD CONSTRAINT requisites_ru_pkey PRIMARY KEY (id);


--
-- Name: sessions sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_pkey PRIMARY KEY (id);


--
-- Name: sessions sessions_session_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_session_id_key UNIQUE (session_id);


--
-- Name: subscriptions subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_pkey PRIMARY KEY (id);


--
-- Name: used_promocodes used_promocodes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.used_promocodes
    ADD CONSTRAINT used_promocodes_pkey PRIMARY KEY (id);


--
-- Name: used_promocodes used_promocodes_promocode_id_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.used_promocodes
    ADD CONSTRAINT used_promocodes_promocode_id_user_id_key UNIQUE (promocode_id, user_id);


--
-- Name: user_agreements user_agreements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_agreements
    ADD CONSTRAINT user_agreements_pkey PRIMARY KEY (id);


--
-- Name: user_agreements user_agreements_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_agreements
    ADD CONSTRAINT user_agreements_user_id_key UNIQUE (user_id);


--
-- Name: user_files user_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_files
    ADD CONSTRAINT user_files_pkey PRIMARY KEY (id);


--
-- Name: user_files user_files_user_id_file_id_unique; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_files
    ADD CONSTRAINT user_files_user_id_file_id_unique UNIQUE (user_id, file_id);


--
-- Name: CONSTRAINT user_files_user_id_file_id_unique ON user_files; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON CONSTRAINT user_files_user_id_file_id_unique ON public.user_files IS 'Ensures a user cannot have duplicate file entries';


--
-- Name: user_permissions user_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_permissions
    ADD CONSTRAINT user_permissions_pkey PRIMARY KEY (id);


--
-- Name: user_subscriptions user_subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_subscriptions
    ADD CONSTRAINT user_subscriptions_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_telegram_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_telegram_id_key UNIQUE (telegram_id);


--
-- Name: idx_admin_actions_admin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_admin_actions_admin ON public.admin_actions USING btree (admin_id, created_at DESC);


--
-- Name: idx_admin_actions_admin_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_admin_actions_admin_id ON public.admin_actions USING btree (admin_id, created_at DESC);


--
-- Name: idx_admin_roles_telegram_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_admin_roles_telegram_id ON public.admin_roles USING btree (telegram_id);


--
-- Name: idx_ar_invite_user_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ar_invite_user_created ON public.ar_invite_links USING btree (user_id, created_at DESC);


--
-- Name: idx_audit_logs_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_logs_entity ON public.audit_logs USING btree (entity_type, entity_id);


--
-- Name: idx_audit_logs_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_logs_timestamp ON public.audit_logs USING btree ("timestamp");


--
-- Name: idx_audit_logs_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_logs_user_id ON public.audit_logs USING btree (user_id);


--
-- Name: idx_favorite_artists_artist_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_favorite_artists_artist_id ON public.favorite_artists USING btree (artist_id);


--
-- Name: idx_favorite_artists_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_favorite_artists_user_id ON public.favorite_artists USING btree (user_id);


--
-- Name: idx_favorite_producers_producer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_favorite_producers_producer_id ON public.favorite_producers USING btree (producer_id);


--
-- Name: idx_favorite_producers_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_favorite_producers_user_id ON public.favorite_producers USING btree (user_id);


--
-- Name: idx_payments_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_payments_status ON public.payments USING btree (status);


--
-- Name: idx_payments_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_payments_timestamp ON public.payments USING btree ("timestamp");


--
-- Name: idx_payments_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_payments_user ON public.payments USING btree (user_id);


--
-- Name: idx_payments_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_payments_user_id ON public.payments USING btree (user_id);


--
-- Name: idx_payments_user_status_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_payments_user_status_date ON public.payments USING btree (user_id, status, "timestamp" DESC) WHERE (status = 'completed'::text);


--
-- Name: idx_promocodes_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_promocodes_active ON public.promocodes USING btree (is_active) WHERE (is_active = true);


--
-- Name: idx_promocodes_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_promocodes_code ON public.promocodes USING btree (code);


--
-- Name: idx_promocodes_code_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_promocodes_code_active ON public.promocodes USING btree (code, is_active, expires_at) WHERE (is_active = true);


--
-- Name: idx_sessions_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sessions_active ON public.sessions USING btree (is_active) WHERE (is_active = true);


--
-- Name: idx_sessions_admin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sessions_admin ON public.sessions USING btree (admin_id);


--
-- Name: idx_subscriptions_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_subscriptions_active ON public.subscriptions USING btree (id, beats_limit, loops_limit) WHERE (is_active = true);


--
-- Name: idx_subscriptions_is_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_subscriptions_is_active ON public.subscriptions USING btree (is_active) WHERE (is_active = true);


--
-- Name: idx_user_files_file_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_files_file_type ON public.user_files USING btree (file_type);


--
-- Name: idx_user_files_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_files_user_id ON public.user_files USING btree (user_id);


--
-- Name: idx_user_files_user_type_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_files_user_type_date ON public.user_files USING btree (user_id, file_type, upload_date DESC);


--
-- Name: INDEX idx_user_files_user_type_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON INDEX public.idx_user_files_user_type_date IS 'Optimizes file listing queries';


--
-- Name: idx_user_limits_view_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_limits_view_active ON public.user_limits_view USING btree (is_active) WHERE (is_active = true);


--
-- Name: idx_user_limits_view_telegram_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_user_limits_view_telegram_id ON public.user_limits_view USING btree (telegram_id);


--
-- Name: idx_user_limits_view_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_limits_view_user_id ON public.user_limits_view USING btree (user_id);


--
-- Name: idx_user_permissions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_permissions_user_id ON public.user_permissions USING btree (user_id);


--
-- Name: idx_user_subscriptions_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_subscriptions_expires_at ON public.user_subscriptions USING btree (expires_at) WHERE (expires_at IS NOT NULL);


--
-- Name: idx_user_subscriptions_unique_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_user_subscriptions_unique_active ON public.user_subscriptions USING btree (user_id, subscription_id);


--
-- Name: INDEX idx_user_subscriptions_unique_active; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON INDEX public.idx_user_subscriptions_unique_active IS 'Ensures one active subscription per user';


--
-- Name: idx_user_subscriptions_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_subscriptions_user ON public.user_subscriptions USING btree (user_id);


--
-- Name: idx_users_active_activity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_active_activity ON public.users USING btree (is_active, last_activity_at DESC NULLS LAST) WHERE (is_active = true);


--
-- Name: INDEX idx_users_active_activity; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON INDEX public.idx_users_active_activity IS 'Composite index for active users with recent activity';


--
-- Name: idx_users_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_created_at ON public.users USING btree (created_at);


--
-- Name: idx_users_is_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_is_active ON public.users USING btree (is_active);


--
-- Name: INDEX idx_users_is_active; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON INDEX public.idx_users_is_active IS 'Index for filtering active/inactive users';


--
-- Name: idx_users_last_activity_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_last_activity_at ON public.users USING btree (last_activity_at DESC NULLS LAST);


--
-- Name: INDEX idx_users_last_activity_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON INDEX public.idx_users_last_activity_at IS 'Index for sorting users by last activity';


--
-- Name: idx_users_limits_covering; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_limits_covering ON public.users USING btree (telegram_id) INCLUDE (id, subscription_id, is_active, last_activity_at);


--
-- Name: idx_users_subscription; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_subscription ON public.users USING btree (subscription_id);


--
-- Name: idx_users_subscription_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_subscription_expiry ON public.users USING btree (subscription_expiry) WHERE (subscription_expiry IS NOT NULL);


--
-- Name: idx_users_subscription_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_subscription_id ON public.users USING btree (subscription_id);


--
-- Name: idx_users_telegram_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_telegram_active ON public.users USING btree (telegram_id, is_active) WHERE (is_active = true);


--
-- Name: INDEX idx_users_telegram_active; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON INDEX public.idx_users_telegram_active IS 'Optimizes user lookups by telegram_id for active users';


--
-- Name: idx_users_telegram_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_telegram_id ON public.users USING btree (telegram_id);


--
-- Name: admins update_admins_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER update_admins_updated_at BEFORE UPDATE ON public.admins FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: user_subscriptions update_user_subscriptions_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER update_user_subscriptions_updated_at BEFORE UPDATE ON public.user_subscriptions FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: users update_users_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON public.users FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();


--
-- Name: admin_permissions admin_permissions_admin_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_permissions
    ADD CONSTRAINT admin_permissions_admin_id_fkey FOREIGN KEY (admin_id) REFERENCES public.admins(id);


--
-- Name: admin_roles admin_roles_added_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.admin_roles
    ADD CONSTRAINT admin_roles_added_by_fkey FOREIGN KEY (added_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: ar_invite_links ar_invite_links_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ar_invite_links
    ADD CONSTRAINT ar_invite_links_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: favorite_artists favorite_artists_artist_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_artists
    ADD CONSTRAINT favorite_artists_artist_id_fkey FOREIGN KEY (artist_id) REFERENCES public.artists(id) ON DELETE CASCADE;


--
-- Name: favorite_artists favorite_artists_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_artists
    ADD CONSTRAINT favorite_artists_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: favorite_producers favorite_producers_producer_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_producers
    ADD CONSTRAINT favorite_producers_producer_id_fkey FOREIGN KEY (producer_id) REFERENCES public.producers(id) ON DELETE CASCADE;


--
-- Name: favorite_producers favorite_producers_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.favorite_producers
    ADD CONSTRAINT favorite_producers_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: payments payments_subscription_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_subscription_id_fkey FOREIGN KEY (subscription_id) REFERENCES public.subscriptions(id) ON DELETE CASCADE;


--
-- Name: payments payments_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: used_promocodes used_promocodes_promocode_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.used_promocodes
    ADD CONSTRAINT used_promocodes_promocode_id_fkey FOREIGN KEY (promocode_id) REFERENCES public.promocodes(id) ON DELETE CASCADE;


--
-- Name: used_promocodes used_promocodes_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.used_promocodes
    ADD CONSTRAINT used_promocodes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_agreements user_agreements_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_agreements
    ADD CONSTRAINT user_agreements_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_files user_files_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_files
    ADD CONSTRAINT user_files_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_permissions user_permissions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_permissions
    ADD CONSTRAINT user_permissions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: user_subscriptions user_subscriptions_subscription_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_subscriptions
    ADD CONSTRAINT user_subscriptions_subscription_id_fkey FOREIGN KEY (subscription_id) REFERENCES public.subscriptions(id);


--
-- Name: user_subscriptions user_subscriptions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_subscriptions
    ADD CONSTRAINT user_subscriptions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- PostgreSQL database dump complete
--

\unrestrict Lc7sxU1BUm8JUYRJe0x2fA5j1fsMniQxF03QaGntBqoYBmg41kQRaCePXwndr76

