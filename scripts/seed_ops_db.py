"""
scripts/seed_ops.py

Populates ops.db with a realistic 7-day interaction history for the demo.
Run once before recording the video to pre-populate the dashboard.

Usage:
    python scripts/seed_ops.py

    # Or inside Docker:
    docker-compose exec app python scripts/seed_ops.py
"""

import json
import sqlite3
import os
from datetime import datetime, timedelta
import random
import sys

DB_PATH = os.environ.get("OPS_DB_PATH", "ops.db")

INTERACTIONS = [
    # ── Day 1 (7 days ago) ────────────────────────────────────────────────
    {
        "days_ago": 7,
        "hour": 9,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about fees for the Maquininha Smart. Agent retrieved RAG context and explained credit/debit rates for the basic plan.",
        "patterns": ["product_inquiry", "rates_question", "maquininha"],
        "risk_level": "low",
    },
    {
        "days_ago": 7,
        "hour": 10,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "User asked for current account balance. Agent retrieved R$5.000,00 via get_account_status and responded with plan details.",
        "patterns": ["balance_check", "account_inquiry"],
        "risk_level": "low",
    },
    {
        "days_ago": 7,
        "hour": 11,
        "user_id": "user_005",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked how to use the phone as a card machine (InfiniteTap). Agent used RAG to explain tap-to-pay setup on iPhone.",
        "patterns": ["product_inquiry", "tap_to_pay", "maquininha_celular"],
        "risk_level": "low",
    },
    {
        "days_ago": 7,
        "hour": 14,
        "user_id": "user_004",
        "agent_used": "customer_support",
        "interaction_type": "transaction_inquiry",
        "summary": "User asked about two chargeback entries in transaction history. Agent explained the estorno process and offered to escalate.",
        "patterns": ["transaction_inquiry", "chargeback", "estorno"],
        "risk_level": "medium",
    },
    {
        "days_ago": 7,
        "hour": 16,
        "user_id": "user_007",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "New prospect asked about starting to accept payments. Agent explained the starter plan, zero PIX fee, and upgrade path based on revenue growth.",
        "patterns": ["product_inquiry", "onboarding", "new_merchant"],
        "risk_level": "low",
    },

    # ── Day 2 ──────────────────────────────────────────────────────────────
    {
        "days_ago": 6,
        "hour": 8,
        "user_id": "user_003",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Suspended user asked why their account was blocked. HIGH risk profile detected (large sequential debits + estorno). Routed to human specialist.",
        "patterns": ["suspension_inquiry", "high_risk", "escalation"],
        "risk_level": "high",
    },
    {
        "days_ago": 6,
        "hour": 9,
        "user_id": "user_001",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about InfinitePay's digital lending product (Empréstimo Inteligente). RAG returned relevant context about eligibility based on transaction volume.",
        "patterns": ["product_inquiry", "lending", "emprestimo"],
        "risk_level": "low",
    },
    {
        "days_ago": 6,
        "hour": 11,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "general_question",
        "summary": "User asked about the last Flamengo game. Agent correctly identified this as out-of-scope for support context and used web search to provide a brief answer before redirecting to InfinitePay topics.",
        "patterns": ["out_of_scope", "general_knowledge", "web_search_used"],
        "risk_level": "low",
    },
    {
        "days_ago": 6,
        "hour": 13,
        "user_id": "user_006",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "High-volume premium user asked about their current transaction fees. Agent used get_plan_rates to confirm premium rates (Débito 0,75%, Crédito 2,69%) and explained antecipação de recebíveis discount.",
        "patterns": ["rates_question", "premium_plan", "account_inquiry"],
        "risk_level": "low",
    },
    {
        "days_ago": 6,
        "hour": 15,
        "user_id": "user_004",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "User explicitly requested to speak to a human agent about chargeback dispute resolution. Routed to specialist with context.",
        "patterns": ["escalation_request", "chargeback", "human_requested"],
        "risk_level": "medium",
    },

    # ── Day 3 ──────────────────────────────────────────────────────────────
    {
        "days_ago": 5,
        "hour": 9,
        "user_id": "user_002",
        "agent_used": "customer_support",
        "interaction_type": "transaction_inquiry",
        "summary": "User asked 'quanto gastei no último mês'. Agent retrieved 6 transactions totaling R$1.755 and broke down PIX vs credit sales.",
        "patterns": ["transaction_inquiry", "monthly_summary"],
        "risk_level": "low",
    },
    {
        "days_ago": 5,
        "hour": 10,
        "user_id": "user_007",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "Prospect asked about PIX Parcelado — how to offer installment payments via PIX to customers. RAG retrieved detailed product explanation.",
        "patterns": ["product_inquiry", "pix_parcelado", "onboarding"],
        "risk_level": "low",
    },
    {
        "days_ago": 5,
        "hour": 11,
        "user_id": "user_005",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "User on starter plan with R$3.000/mês revenue asked about their rates. Agent explained current rates and proactively mentioned basic plan eligibility at R$10.000/mês threshold.",
        "patterns": ["rates_question", "upsell", "plan_upgrade"],
        "risk_level": "low",
    },
    {
        "days_ago": 5,
        "hour": 14,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "transaction_inquiry",
        "summary": "User asked about a specific R$2.100 parcelada transaction. Agent retrieved the transaction detail (Venda parcelada — Loja Bella Moda, 12x) and explained the antecipação timeline.",
        "patterns": ["transaction_inquiry", "installment_sale", "antecipacao"],
        "risk_level": "low",
    },
    {
        "days_ago": 5,
        "hour": 16,
        "user_id": "user_003",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Suspended user returned asking about account reactivation timeline. HIGH risk maintained. Second escalation to human team with updated context.",
        "patterns": ["suspension_inquiry", "reactivation", "high_risk", "repeat_contact"],
        "risk_level": "high",
    },

    # ── Day 4 ──────────────────────────────────────────────────────────────
    {
        "days_ago": 4,
        "hour": 8,
        "user_id": "user_006",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about InfinitePay's checkout integration for their e-commerce. RAG retrieved information about the Checkout product and developer API.",
        "patterns": ["product_inquiry", "checkout", "ecommerce", "api"],
        "risk_level": "low",
    },
    {
        "days_ago": 4,
        "hour": 10,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about boleto generation for customers who don't have cards. RAG explained the boleto product and zero-fee structure.",
        "patterns": ["product_inquiry", "boleto", "payment_methods"],
        "risk_level": "low",
    },
    {
        "days_ago": 4,
        "hour": 11,
        "user_id": "user_004",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "User asked about account balance and upcoming receivables. Agent retrieved balance (R$3.200) and explained the antecipação de recebíveis timeline for their parcelada sale.",
        "patterns": ["balance_check", "receivables", "account_inquiry"],
        "risk_level": "medium",
    },
    {
        "days_ago": 4,
        "hour": 15,
        "user_id": "user_005",
        "agent_used": "customer_support",
        "interaction_type": "transaction_inquiry",
        "summary": "User noticed 8 PIX transactions on the same day and asked if that was normal. Agent explained transaction history, confirmed all were legitimate sales, and noted no limit on PIX transaction frequency.",
        "patterns": ["transaction_inquiry", "frequency_question", "pix"],
        "risk_level": "medium",
    },

    # ── Day 5 ──────────────────────────────────────────────────────────────
    {
        "days_ago": 3,
        "hour": 9,
        "user_id": "user_001",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about the InfinitePay Cartão Virtual and cashback program. RAG returned 1.5% cashback details and virtual card usage for purchases.",
        "patterns": ["product_inquiry", "cartao_virtual", "cashback"],
        "risk_level": "low",
    },
    {
        "days_ago": 3,
        "hour": 10,
        "user_id": "user_007",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "Prospect with no transactions asked about their account status and how to start selling. Agent explained starter plan setup and offered commercial team contact.",
        "patterns": ["onboarding", "new_merchant", "no_plan", "upsell"],
        "risk_level": "low",
    },
    {
        "days_ago": 3,
        "hour": 11,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "general_question",
        "summary": "User asked about São Paulo news. Agent identified the query as out-of-scope, used web search to briefly answer, and redirected to InfinitePay support topics.",
        "patterns": ["out_of_scope", "general_knowledge", "web_search_used"],
        "risk_level": "low",
    },
    {
        "days_ago": 3,
        "hour": 14,
        "user_id": "user_006",
        "agent_used": "customer_support",
        "interaction_type": "transaction_inquiry",
        "summary": "High-volume user asked about their R$450 antecipação fee transaction. Agent explained the fee structure for early receivable access on their R$9.800 parcelada sale.",
        "patterns": ["transaction_inquiry", "antecipacao_fee", "premium_plan"],
        "risk_level": "low",
    },

    # ── Day 6 ──────────────────────────────────────────────────────────────
    {
        "days_ago": 2,
        "hour": 9,
        "user_id": "user_004",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about Link de Pagamento for selling remotely to customers outside São Paulo. RAG explained the product, 12x installment support, and link sharing.",
        "patterns": ["product_inquiry", "link_pagamento", "remote_sales"],
        "risk_level": "low",
    },
    {
        "days_ago": 2,
        "hour": 11,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "User asked 'qual o saldo da minha conta'. Agent retrieved R$5.000,00 and added context about the two recent PIX sales not yet settled.",
        "patterns": ["balance_check", "settlement_timing"],
        "risk_level": "low",
    },
    {
        "days_ago": 2,
        "hour": 13,
        "user_id": "user_005",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "Freelancer asked about Gestão de Cobrança for automating recurring client invoices. RAG explained the cobrança automation and boleto/PIX integration.",
        "patterns": ["product_inquiry", "gestao_cobranca", "recurring_billing"],
        "risk_level": "low",
    },
    {
        "days_ago": 2,
        "hour": 15,
        "user_id": "user_003",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Third contact from suspended user. Requested urgent reactivation. HIGH risk maintained pending risk team review. Escalated with full interaction history context.",
        "patterns": ["suspension_inquiry", "urgent_escalation", "high_risk", "repeat_contact"],
        "risk_level": "high",
    },

    # ── Day 7 (today) ─────────────────────────────────────────────────────
    {
        "days_ago": 0,
        "hour": 9,
        "user_id": "user_002",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "User asked 'pode me informar as taxas da minha conta'. Agent used get_plan_rates for basic plan: PIX 0%, Débito 1,09%, Crédito 2,99%, and mentioned revenue threshold for pro plan upgrade.",
        "patterns": ["rates_question", "plan_inquiry", "upsell_opportunity"],
        "risk_level": "low",
    },
    {
        "days_ago": 0,
        "hour": 10,
        "user_id": "user_006",
        "agent_used": "knowledge",
        "interaction_type": "product_inquiry",
        "summary": "User asked about Pix Parcelado for their electronics customers — whether buyers can pay in installments via PIX. RAG explained the product and merchant eligibility.",
        "patterns": ["product_inquiry", "pix_parcelado", "premium_merchant"],
        "risk_level": "low",
    },
    {
        "days_ago": 0,
        "hour": 11,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "account_inquiry",
        "summary": "User asked 'qual o saldo da minha conta' followed by 'pode me informar as taxas da minha conta'. Multi-turn conversation maintained context. Agent retrieved balance and then plan rates in the same session.",
        "patterns": ["balance_check", "rates_question", "multi_turn", "context_maintained"],
        "risk_level": "low",
    },
]


def seed(db_path: str = DB_PATH, clean: bool = False) -> None:
    conn = sqlite3.connect(db_path)

    if clean:
        cursor = conn.execute("DELETE FROM interaction_logs")
        conn.commit()
        print(f"Cleared {cursor.rowcount} existing interactions.")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS interaction_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            user_id TEXT NOT NULL,
            agent_used TEXT NOT NULL,
            interaction_type TEXT NOT NULL,
            summary TEXT NOT NULL,
            patterns TEXT NOT NULL,
            risk_level TEXT NOT NULL DEFAULT 'low'
        )
    """)

    now = datetime.utcnow()

    for entry in INTERACTIONS:
        ts = now - timedelta(days=entry["days_ago"])
        ts = ts.replace(
            hour=entry["hour"],
            minute=random.randint(0, 59),
            second=random.randint(0, 59),
            microsecond=0,
        )

        conn.execute(
            """
            INSERT INTO interaction_logs
                (timestamp, user_id, agent_used, interaction_type, summary, patterns, risk_level)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts.isoformat(),
                entry["user_id"],
                entry["agent_used"],
                entry["interaction_type"],
                entry["summary"],
                json.dumps(entry["patterns"]),
                entry["risk_level"],
            ),
        )

    conn.commit()
    conn.close()

    total = len(INTERACTIONS)
    high = sum(1 for e in INTERACTIONS if e["risk_level"] == "high")
    medium = sum(1 for e in INTERACTIONS if e["risk_level"] == "medium")
    escalations = sum(1 for e in INTERACTIONS if e["agent_used"] == "human_redirect")
    knowledge = sum(1 for e in INTERACTIONS if e["agent_used"] == "knowledge")
    support = sum(1 for e in INTERACTIONS if e["agent_used"] == "customer_support")

    print(f"✓ Seeded {total} interactions into {db_path}")
    print(f"  Knowledge: {knowledge}  |  Support: {support}  |  Escalations: {escalations}")
    print(f"  Risk — Low: {total-high-medium}  |  Medium: {medium}  |  High: {high}")
    print(f"  Date range: {total} interactions over 7 days")


if __name__ == "__main__":
    clean_flag = "--clean" in sys.argv
    seed(clean=clean_flag)