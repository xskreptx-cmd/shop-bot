# Architecture

## Purpose

This document describes the high-level architecture of the Telegram digital-goods shop in this repository. It is an architectural overview, not a claim that every operational or failure-handling path has been independently audited.

## Components

- **Telegram client:** Customer or administrator interacts with the bot through Telegram.
- **Telegram Bot API:** Delivers updates and sends bot responses.
- **Python application (`bot.py`):** Handles bot routing and application workflows.
- **Internationalization (`i18n.py`):** Holds language-related text and localization helpers.
- **SQLite database:** Persists application data.
- **FazerCards API:** External provider used for digital product fulfillment.
- **OxaPay:** External payment provider.
- **Telegram Stars:** Telegram-native payment method.

## High-level flow

```mermaid
flowchart TD
    U[Customer / Administrator] --> TG[Telegram]
    TG <--> API[Telegram Bot API]
    API <--> APP[Python application<br/>bot.py]
    APP <--> I18N[i18n.py]
    APP <--> DB[(SQLite database)]
    APP <--> F[FazerCards API<br/>product fulfillment]
    APP <--> O[OxaPay<br/>payment provider]
    APP <--> S[Telegram Stars]
```

## Typical customer journey

1. A customer opens the bot and navigates the available product interface.
2. The application processes the customer's Telegram update.
3. The application reads or updates the relevant application data in SQLite.
4. The customer selects a product and proceeds through the configured order flow.
5. The selected payment method is handled through the relevant provider integration.
6. When the application receives and processes the relevant payment/provider result, the configured fulfillment workflow can interact with FazerCards.
7. The bot returns the resulting status to the customer.

The exact sequence and safeguards depend on the implementation and provider response behavior. This diagram intentionally describes the logical integrations rather than asserting unverified transaction guarantees.

## Data and integration boundaries

| Component | Responsibility |
|---|---|
| `bot.py` | Telegram handlers and application workflows |
| `i18n.py` | Language and localized text |
| SQLite | Persistent application data |
| FazerCards API | External digital-product fulfillment |
| OxaPay | External payment processing |
| Telegram Stars | Telegram-native payment flow |

## Operational considerations

For a production deployment, explicitly verify:

- Payment notifications are authenticated and validated.
- Repeated provider notifications cannot unintentionally fulfill the same order more than once.
- Order states remain consistent when a provider request times out.
- Failed fulfillment is visible to an administrator and can be safely retried.
- Provider credentials and Telegram tokens are kept outside source control.
- Database backups and restore procedures are tested.

These are recommended verification points; this document does not claim that every item has already been implemented or independently tested.
