"""
scripts/seed_ops_db.py

Populates ops.db with a realistic 7-day interaction history for the demo.
Covers: product scope questions, billing confusion, feature misuse,
onboarding friction, out-of-scope, risk escalations, multi-turn support.

Usage:
    python scripts/seed_ops_db.py --clean
"""

import json
import sqlite3
import os
import sys
from datetime import datetime, timedelta
import random

DB_PATH = os.environ.get("OPS_DB_PATH", "ops.db")

INTERACTIONS = [

    # ── DAY 7 (oldest) ────────────────────────────────────────────────────
    # Merchant confused about what InfinitePay actually covers
    {
        "days_ago": 7, "hour": 9,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "product_scope_confusion",
        "summary": "Merchant asked if InfinitePay has a loyalty points program for customers. RAG found no relevant content. Web search confirmed InfinitePay does not offer a loyalty/rewards program. Agent clarified scope and suggested cashback card as closest alternative.",
        "patterns": ["out_of_scope_product", "feature_not_available", "scope_clarification"],
        "risk_level": "low",
    },
    {
        "days_ago": 7, "hour": 10,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "billing_confusion",
        "summary": "Merchant asked why R$150 was debited from account. Agent identified the charge as 'Taxa mensal — InfinitePay' from transaction history dated 10/03/2026. Explained the monthly fee structure and confirmed it was expected.",
        "patterns": ["billing_inquiry", "charge_dispute", "transaction_identified"],
        "risk_level": "low",
    },
    {
        "days_ago": 7, "hour": 11,
        "user_id": "user_005",
        "agent_used": "knowledge",
        "interaction_type": "feature_misuse_question",
        "summary": "Freelancer asked if she can use InfinitePay to split a payment between two people (co-payment). RAG returned no direct match. Agent explained this feature doesn't exist natively but suggested Link de Pagamento as a workaround for remote collection.",
        "patterns": ["feature_not_available", "workaround_suggested", "link_pagamento"],
        "risk_level": "low",
    },
    {
        "days_ago": 7, "hour": 14,
        "user_id": "user_004",
        "agent_used": "customer_support",
        "interaction_type": "chargeback_confusion",
        "summary": "Auto parts merchant confused about two chargeback debits — thought estornos and chargebacks were the same thing. Agent explained the difference: estorno is merchant-initiated, chargeback is customer-disputed via card issuer. Offered to escalate for dispute resolution.",
        "patterns": ["chargeback_confusion", "estorno_vs_chargeback", "education"],
        "risk_level": "medium",
    },
    {
        "days_ago": 7, "hour": 16,
        "user_id": "user_007",
        "agent_used": "knowledge",
        "interaction_type": "onboarding_friction",
        "summary": "New prospect asked if they need a CNPJ to start accepting payments. RAG confirmed CPF is accepted for the starter plan. Agent explained the onboarding flow and that switching to PJ later unlocks higher limits.",
        "patterns": ["onboarding", "cnpj_cpf_question", "new_merchant", "plan_education"],
        "risk_level": "low",
    },

    # ── DAY 6 ─────────────────────────────────────────────────────────────
    {
        "days_ago": 6, "hour": 8,
        "user_id": "user_003",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Suspended merchant asked why account was blocked. HIGH risk: sequential large debits totaling R$18.300 and estorno within 24h flagged as fraud pattern. Routed to risk team specialist with full transaction context.",
        "patterns": ["suspension_inquiry", "high_risk", "escalation", "fraud_pattern"],
        "risk_level": "high",
    },
    {
        "days_ago": 6, "hour": 9,
        "user_id": "user_006",
        "agent_used": "knowledge",
        "interaction_type": "product_scope_confusion",
        "summary": "Premium electronics merchant asked if InfinitePay integrates natively with their Shopify store. RAG found no Shopify integration page. Web search confirmed no native Shopify plugin exists. Agent suggested using the payment link or checkout API as alternatives.",
        "patterns": ["integration_question", "shopify", "feature_not_available", "api_alternative"],
        "risk_level": "low",
    },
    {
        "days_ago": 6, "hour": 11,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "out_of_scope",
        "summary": "Merchant asked about the last Flamengo match. Agent used web_search_broad, answered in one sentence in Portuguese, and redirected to InfinitePay topics. User then asked about boleto — context maintained.",
        "patterns": ["out_of_scope", "sports_question", "graceful_redirect", "context_maintained"],
        "risk_level": "low",
    },
    {
        "days_ago": 6, "hour": 13,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "plan_upgrade_confusion",
        "summary": "Pro plan merchant asked why her rates didn't change after hitting R$72k revenue. Agent explained that rates are tied to declared revenue bands, confirmed she's on the correct pro tier, and clarified that premium requires R$100k/mês. No upsell triggered — she's not yet at threshold.",
        "patterns": ["plan_confusion", "rate_unchanged", "threshold_education", "no_upsell"],
        "risk_level": "low",
    },
    {
        "days_ago": 6, "hour": 15,
        "user_id": "user_004",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Auto parts merchant explicitly requested human agent for chargeback dispute after second occurrence this month. Escalated with transaction history context. MEDIUM risk maintained.",
        "patterns": ["escalation_request", "chargeback_dispute", "human_requested", "repeat_issue"],
        "risk_level": "medium",
    },

    # ── DAY 5 ─────────────────────────────────────────────────────────────
    {
        "days_ago": 5, "hour": 9,
        "user_id": "user_002",
        "agent_used": "customer_support",
        "interaction_type": "spending_inquiry",
        "summary": "Merchant asked 'quanto gastei no último mês'. Agent retrieved 6 transactions totaling R$1.755 in sales, identified the R$150 taxa mensal debit, and summarized net position. Multi-turn: user then asked about PIX vs credit split.",
        "patterns": ["spending_inquiry", "monthly_summary", "multi_turn", "transaction_breakdown"],
        "risk_level": "low",
    },
    {
        "days_ago": 5, "hour": 10,
        "user_id": "user_007",
        "agent_used": "knowledge",
        "interaction_type": "product_scope_confusion",
        "summary": "Prospect asked if InfinitePay offers a POS system with inventory management. RAG returned PDV page but no inventory module content. Agent clarified InfinitePay PDV handles sales but not inventory — suggested third-party integrations via API for stock control.",
        "patterns": ["pdv_question", "inventory_scope", "feature_not_available", "api_suggestion"],
        "risk_level": "low",
    },
    {
        "days_ago": 5, "hour": 11,
        "user_id": "user_005",
        "agent_used": "customer_support",
        "interaction_type": "plan_upsell",
        "summary": "Starter plan freelancer asked about her rates. Agent retrieved R$3.000/mês revenue, confirmed current starter rates, and noted she's below the R$10.000 basic threshold — no upsell triggered. Explained what would change when she grows.",
        "patterns": ["rates_question", "plan_education", "upsell_not_triggered", "growth_path"],
        "risk_level": "low",
    },
    {
        "days_ago": 5, "hour": 14,
        "user_id": "user_006",
        "agent_used": "customer_support",
        "interaction_type": "antecipacao_inquiry",
        "summary": "Premium merchant questioned R$450 antecipação fee on a R$9.800 parcelada sale. Agent explained the early receivable discount rate, confirmed the fee was correct at ~4.6%, and explained the alternative of waiting for natural settlement.",
        "patterns": ["antecipacao_fee", "fee_dispute_resolved", "premium_merchant", "education"],
        "risk_level": "low",
    },
    {
        "days_ago": 5, "hour": 16,
        "user_id": "user_003",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Suspended merchant returned asking about reactivation timeline. HIGH risk maintained. Second contact escalated with updated context — risk team notified of repeat contact.",
        "patterns": ["suspension_reactivation", "high_risk", "repeat_contact", "escalation"],
        "risk_level": "high",
    },

    # ── DAY 4 ─────────────────────────────────────────────────────────────
    {
        "days_ago": 4, "hour": 9,
        "user_id": "user_006",
        "agent_used": "knowledge",
        "interaction_type": "product_scope_confusion",
        "summary": "Electronics merchant asked if customers can pay with American Express via InfinitePay. RAG returned no Amex-specific content. Web search confirmed InfinitePay processes Visa, Mastercard, and Elo — not Amex. Agent clarified card network scope.",
        "patterns": ["card_network_question", "amex_not_supported", "scope_clarification"],
        "risk_level": "low",
    },
    {
        "days_ago": 4, "hour": 10,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "feature_education",
        "summary": "Merchant asked how boleto generation works for customers without cards. RAG retrieved boleto product page. Agent explained zero-fee boleto, CPF/CNPJ requirement, and 3-day expiry default. Multi-turn: user then asked about boleto with PIX fallback.",
        "patterns": ["boleto_education", "payment_methods", "multi_turn"],
        "risk_level": "low",
    },
    {
        "days_ago": 4, "hour": 12,
        "user_id": "user_004",
        "agent_used": "customer_support",
        "interaction_type": "receivables_inquiry",
        "summary": "Auto parts merchant asked about upcoming receivables from a parcelada sale. Agent retrieved balance R$3.200 and explained settlement timeline for credit_12x sales — T+30 for first installment, monthly thereafter.",
        "patterns": ["receivables_inquiry", "settlement_timeline", "credit_12x"],
        "risk_level": "medium",
    },
    {
        "days_ago": 4, "hour": 15,
        "user_id": "user_005",
        "agent_used": "customer_support",
        "interaction_type": "frequency_anomaly_inquiry",
        "summary": "Freelancer noticed 8 PIX transactions on one day and asked if there was a daily limit. Agent confirmed no limit on PIX frequency, retrieved all 8 transactions (all legitimate client payments), and noted the account is in good standing.",
        "patterns": ["pix_frequency", "limit_question", "anomaly_clarified", "account_healthy"],
        "risk_level": "medium",
    },

    # ── DAY 3 ─────────────────────────────────────────────────────────────
    {
        "days_ago": 3, "hour": 9,
        "user_id": "user_001",
        "agent_used": "knowledge",
        "interaction_type": "product_scope_confusion",
        "summary": "Pro merchant asked if InfinitePay offers multi-user access so her employee can process sales independently. RAG found no multi-user/team account content. Agent clarified this feature isn't available and suggested the PDV app as a single-operator workaround.",
        "patterns": ["multi_user_question", "feature_not_available", "pdv_workaround", "scope_clarification"],
        "risk_level": "low",
    },
    {
        "days_ago": 3, "hour": 10,
        "user_id": "user_007",
        "agent_used": "customer_support",
        "interaction_type": "onboarding_friction",
        "summary": "Prospect with R$0 revenue asked how to start selling. Agent retrieved account status (starter, no transactions), explained the free setup flow, confirmed PIX zero, and offered to explain any product. Warm onboarding response — no upsell as revenue is zero.",
        "patterns": ["onboarding", "new_merchant", "zero_revenue", "product_education"],
        "risk_level": "low",
    },
    {
        "days_ago": 3, "hour": 11,
        "user_id": "user_002",
        "agent_used": "knowledge",
        "interaction_type": "out_of_scope",
        "summary": "Merchant asked about São Paulo news. Agent used web_search_broad, answered briefly in Portuguese, redirected to InfinitePay support. No friction — user accepted redirect and asked about Gestão de Cobrança next.",
        "patterns": ["out_of_scope", "news_question", "graceful_redirect"],
        "risk_level": "low",
    },
    {
        "days_ago": 3, "hour": 14,
        "user_id": "user_006",
        "agent_used": "customer_support",
        "interaction_type": "billing_confusion",
        "summary": "Premium merchant questioned whether antecipação fees are fixed or variable. Agent explained fees are percentage-based on amount anticipated and time to natural settlement — not a fixed monthly charge. Merchant satisfied, no escalation.",
        "patterns": ["antecipacao_education", "fee_structure_question", "resolved"],
        "risk_level": "low",
    },

    # ── DAY 2 ─────────────────────────────────────────────────────────────
    {
        "days_ago": 2, "hour": 9,
        "user_id": "user_004",
        "agent_used": "knowledge",
        "interaction_type": "feature_education",
        "summary": "Auto parts merchant asked about Link de Pagamento for selling to customers outside São Paulo. RAG retrieved full product page. Agent explained remote payment link, 12x installment support, and sharing via WhatsApp. User followed up asking about link expiry.",
        "patterns": ["link_pagamento", "remote_sales", "multi_turn", "feature_education"],
        "risk_level": "low",
    },
    {
        "days_ago": 2, "hour": 11,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "multi_turn_support",
        "summary": "Multi-turn session: user asked balance (R$5.000), then asked about plan rates (Pro tier returned), then asked if she qualifies for Premium. Agent confirmed R$72k is below R$100k Premium threshold — correctly no upsell. Context maintained across all three turns.",
        "patterns": ["balance_check", "rates_question", "plan_threshold", "multi_turn", "context_maintained"],
        "risk_level": "low",
    },
    {
        "days_ago": 2, "hour": 13,
        "user_id": "user_005",
        "agent_used": "knowledge",
        "interaction_type": "feature_education",
        "summary": "Freelancer asked about Gestão de Cobrança for automating recurring client invoices. RAG returned cobrança automation content. Agent explained scheduled billing, multa/juros configuration, and PIX + boleto integration.",
        "patterns": ["gestao_cobranca", "recurring_billing", "automation_education"],
        "risk_level": "low",
    },
    {
        "days_ago": 2, "hour": 15,
        "user_id": "user_003",
        "agent_used": "human_redirect",
        "interaction_type": "escalation",
        "summary": "Third contact from suspended merchant requesting urgent reactivation. HIGH risk maintained. Escalated with full interaction history — three contacts in 5 days noted as priority flag for risk team.",
        "patterns": ["suspension_urgent", "high_risk", "third_contact", "priority_escalation"],
        "risk_level": "high",
    },

    # ── DAY 1 (today) ─────────────────────────────────────────────────────
    {
        "days_ago": 0, "hour": 9,
        "user_id": "user_002",
        "agent_used": "customer_support",
        "interaction_type": "rates_inquiry",
        "summary": "Merchant asked for current plan rates. Agent retrieved Basic tier: PIX grátis, Débito 1,09%, Crédito 1x 2,99%. Revenue R$15.000 — above basic threshold but below Pro (R$50k). Agent mentioned Pro upgrade path proactively.",
        "patterns": ["rates_question", "plan_inquiry", "upsell_mentioned", "basic_to_pro"],
        "risk_level": "low",
    },
    {
        "days_ago": 0, "hour": 10,
        "user_id": "user_006",
        "agent_used": "knowledge",
        "interaction_type": "product_scope_confusion",
        "summary": "Premium merchant asked if InfinitePay supports recurring subscription billing for SaaS customers. RAG found Gestão de Cobrança but no native subscription/SaaS billing. Agent clarified scope — recurring invoices yes, automatic subscription charging no.",
        "patterns": ["subscription_billing", "saas_question", "feature_partial", "scope_clarification"],
        "risk_level": "low",
    },
    {
        "days_ago": 0, "hour": 11,
        "user_id": "user_001",
        "agent_used": "customer_support",
        "interaction_type": "multi_turn_support",
        "summary": "Alice asked balance then rates in sequence. Agent maintained context — second response referenced the account data from first call without re-querying. Pro rates returned correctly. No upsell (R$72k < R$100k Premium threshold).",
        "patterns": ["balance_check", "rates_question", "multi_turn", "context_maintained", "no_upsell"],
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
    scope = sum(1 for e in INTERACTIONS if e["interaction_type"] in (
        "product_scope_confusion", "out_of_scope", "onboarding_friction"
    ))

    print(f"✓ Seeded {total} interactions into {db_path}")
    print(f"  Knowledge: {knowledge}  |  Support: {support}  |  Escalations: {escalations}")
    print(f"  Risk — Low: {total-high-medium}  |  Medium: {medium}  |  High: {high}")
    print(f"  Scope/product confusion: {scope}")
    print(f"  Date range: {total} interactions over 7 days")


if __name__ == "__main__":
    clean_flag = "--clean" in sys.argv
    seed(clean=clean_flag)