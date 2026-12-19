# Shop Bot

A Telegram-based digital goods shop built with Python and aiogram 3. The project integrates external product fulfillment and payment providers, with SQLite used for application data.

**Documentation language:** German and English  
**Project status:** Personal project / actively developed  
**Development approach:** AI-assisted development with hands-on review, configuration, debugging, and maintenance.

## Overview

The bot is designed to let customers browse digital products, place orders, and complete payments inside Telegram. It connects to external services for product fulfillment and payment processing.

### Main capabilities

- Telegram bot interface built with **aiogram 3**
- Product and order workflows
- Integration with **FazerCards** for digital product fulfillment
- Payment integration with **OxaPay**
- Support for **Telegram Stars**
- SQLite-backed application data using `aiosqlite`
- Asynchronous HTTP requests using `aiohttp`
- Separate internationalization module (`i18n.py`)
- Administrative and support-related workflows

The exact availability of individual products and payment methods depends on provider configuration and credentials.

## Technology stack

| Area | Technology |
|---|---|
| Language | Python |
| Telegram framework | aiogram 3 |
| Async HTTP | aiohttp |
| Database access | aiosqlite |
| Database | SQLite |
| Product fulfillment | FazerCards API |
| Payments | OxaPay, Telegram Stars |
| Configuration | Environment variables (`.env`) |

## Project structure

```text
shop-bot/
├── bot.py
├── i18n.py
├── requirements.txt
├── .env.example
├── README.md
├── ARCHITECTURE.md
└── SECURITY.md
```

## Setup

### 1. Requirements

- Python 3.10 or newer (use the version supported by the installed dependencies)
- A Telegram bot token from BotFather
- Provider credentials for the services you intend to enable

### 2. Install dependencies

```bash
python -m venv .venv
```

Activate the environment:

**Linux / macOS**
```bash
source .venv/bin/activate
```

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

Install packages:

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file:

```bash
cp .env.example .env
```

On Windows, copy `.env.example` to `.env` manually or use:

```powershell
Copy-Item .env.example .env
```

Fill in the values in `.env`. Never commit real credentials.

| Variable | Purpose |
|---|---|
| `BOT_TOKEN` | Telegram bot token |
| `FAZER_API_KEY` | FazerCards API credential |
| `OXAPAY_MERCHANT_KEY` | OxaPay merchant credential |
| `ADMIN_ID` | Telegram user ID authorized for configured admin functions |
| `SUPPORT_USERNAME` | Support contact shown by the bot |
| `REVIEWS_URL` | Reviews destination |
| `CHAT_URL` | Community or chat destination |

Some integrations may require additional setup on the provider side. Keep `.env.example` as a list of variable names and safe placeholders only.

### 4. Run

```bash
python bot.py
```

Check the terminal output and provider dashboards for startup or integration errors.

## Architecture and security

- See [ARCHITECTURE.md](ARCHITECTURE.md) for a high-level component overview.
- See [SECURITY.md](SECURITY.md) for credential handling and operational security recommendations.

## Important notes

- This repository documents a personal software project. It is not presented as a certified payment platform or audited commercial product.
- External API behavior, availability, fees, and product catalogs are controlled by their respective providers.
- Before handling real customer transactions, test payment confirmation, duplicate notifications, failed fulfillment, refunds, and recovery procedures in a controlled environment.
- Do not use real customer data or production credentials in test environments.

## Development transparency

This project was developed with AI assistance. The developer performs project configuration, integration work, testing, debugging, code review, and ongoing maintenance with AI support. The repository is shared as a practical demonstration of Python automation, asynchronous programming, Telegram bot development, API integration, and iterative software development.

---

# Shop Bot

Ein Telegram-Shop für digitale Produkte, entwickelt mit Python und aiogram 3. Das Projekt verbindet externe Dienste für Produktbereitstellung und Zahlungsabwicklung. SQLite wird für Anwendungsdaten verwendet.

**Dokumentationssprachen:** Deutsch und Englisch  
**Projektstatus:** Persönliches Projekt / laufende Weiterentwicklung  
**Entwicklungsansatz:** KI-unterstützte Entwicklung mit eigener Prüfung, Konfiguration, Fehlersuche und Wartung.

## Überblick

Der Bot ermöglicht Kunden, digitale Produkte in Telegram anzusehen, Bestellungen aufzugeben und Zahlungen abzuschließen. Für die Produktbereitstellung und Zahlungsabwicklung werden externe Dienste angebunden.

### Zentrale Funktionen

- Telegram-Benutzeroberfläche mit **aiogram 3**
- Produkt- und Bestellabläufe
- Anbindung der **FazerCards API** zur Bereitstellung digitaler Produkte
- Zahlungsintegration mit **OxaPay**
- Unterstützung von **Telegram Stars**
- Speicherung von Anwendungsdaten mit SQLite und `aiosqlite`
- Asynchrone HTTP-Anfragen mit `aiohttp`
- Separates Modul für Internationalisierung (`i18n.py`)
- Funktionen für Administration und Support

Welche Produkte und Zahlungsarten verfügbar sind, hängt von der jeweiligen Konfiguration und den Zugangsdaten der Anbieter ab.

## Technologien

| Bereich | Technologie |
|---|---|
| Programmiersprache | Python |
| Telegram-Framework | aiogram 3 |
| Asynchrones HTTP | aiohttp |
| Datenbankzugriff | aiosqlite |
| Datenbank | SQLite |
| Produktbereitstellung | FazerCards API |
| Zahlungen | OxaPay, Telegram Stars |
| Konfiguration | Umgebungsvariablen (`.env`) |

## Installation

1. Python 3.10 oder neuer installieren (abhängig von den tatsächlich unterstützten Paketversionen).
2. Virtuelle Umgebung erstellen:

```bash
python -m venv .venv
```

3. Umgebung aktivieren:

```bash
source .venv/bin/activate
```

Unter Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

4. Abhängigkeiten installieren:

```bash
pip install -r requirements.txt
```

5. `.env.example` nach `.env` kopieren und die eigenen Zugangsdaten eintragen:

```bash
cp .env.example .env
```

6. Bot starten:

```bash
python bot.py
```

## Konfiguration

| Variable | Zweck |
|---|---|
| `BOT_TOKEN` | Telegram-Bot-Token |
| `FAZER_API_KEY` | Zugangsdaten für die FazerCards API |
| `OXAPAY_MERCHANT_KEY` | Händler-Zugangsdaten für OxaPay |
| `ADMIN_ID` | Telegram-Benutzer-ID für konfigurierte Administratorfunktionen |
| `SUPPORT_USERNAME` | Support-Kontakt |
| `REVIEWS_URL` | Link zu Bewertungen |
| `CHAT_URL` | Link zu Community oder Chat |

Echte Zugangsdaten gehören ausschließlich in `.env` und dürfen nicht in Git eingecheckt werden.

## Hinweise

Dieses Repository ist ein persönliches Entwicklungsprojekt und wird nicht als zertifizierte Zahlungsplattform oder unabhängig geprüftes kommerzielles Produkt dargestellt. Vor einem Einsatz mit echten Kundentransaktionen sollten insbesondere Zahlungsbestätigung, doppelte Benachrichtigungen, fehlgeschlagene Produktbereitstellung, Rückerstattungen und Wiederherstellungsabläufe kontrolliert getestet werden.

Die Entwicklung erfolgte KI-unterstützt. Der Entwickler übernimmt Projektkonfiguration, Integrationsarbeit, Tests, Fehlersuche, Codeprüfung und laufende Wartung mit Unterstützung von KI.
