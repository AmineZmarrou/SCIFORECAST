-- Isolation logique des données par service (compatible PostgreSQL 16).
-- Ne modifie pas les tables existantes du volume Docker déjà initialisé.
CREATE SCHEMA IF NOT EXISTS collection_svc;
CREATE SCHEMA IF NOT EXISTS jobs_svc;
CREATE SCHEMA IF NOT EXISTS rag_meta_svc;
CREATE SCHEMA IF NOT EXISTS audit_events_svc;
