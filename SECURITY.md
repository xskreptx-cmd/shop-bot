# Security

## Scope

This document records security practices and checks relevant to this repository. It distinguishes configuration guidance from controls that must be verified in the running application. It is not a security audit or certification.

## Secrets and configuration

The project uses environment variables for sensitive configuration. The example configuration includes:

- `BOT_TOKEN`
- `FAZER_API_KEY`
- `OXAPAY_MERCHANT_KEY`
- `ADMIN_ID`
- `SUPPORT_USERNAME`
- `REVIEWS_URL`
- `CHAT_URL`

Rules:

1. Store real values in a local `.env` file or a deployment secret manager.
2. Never commit `.env`, provider keys, bot tokens, database credentials, or private customer data.
3. Keep `.env.example` limited to variable names and non-sensitive placeholders.
4. If a credential is exposed, revoke or rotate it with the relevant provider immediately.
5. Restrict access to the machine and account that run the bot.

## Repository hygiene

Before publishing changes:

- Check staged files for `.env`, database files, logs, backups, and exported customer data.
- Review diffs for tokens, API keys, passwords, private URLs, and personal information.
- Keep generated files and local virtual environments out of Git.
- Use a `.gitignore` appropriate for Python and the deployment environment.

Example entries to consider:

```gitignore
.env
.venv/
venv/
__pycache__/
*.py[cod]
*.db
*.sqlite
*.sqlite3
*.log
*.bak
```

Only add ignore patterns after checking that they do not hide files intentionally tracked by the project.

## Administrator access

- Keep `ADMIN_ID` private and configure only trusted Telegram account IDs.
- Verify that administrative handlers check the sender's identity on every privileged action.
- Do not rely on a button being hidden as the only authorization check.
- Review admin actions that affect balances, orders, products, or customer data.

These are verification recommendations; confirm the actual handler checks in the code before describing them as implemented.

## Payments and fulfillment

Payment and product fulfillment involve external services. Before live use, test and verify:

- Provider callbacks or status responses are validated according to the provider's current documentation.
- Order IDs and amounts are matched to the expected order.
- Payment status transitions are controlled and recorded.
- Duplicate notifications and retry behavior do not cause duplicate fulfillment.
- Timeouts and provider outages leave orders in a recoverable state.
- Refunds, cancellations, and failed deliveries have a documented support procedure.
- Provider API keys have only the permissions required for the integration.

Do not assume that a successful HTTP response alone proves that an order is paid or fulfilled; validate the provider-specific response fields and transaction state.

## Database and customer data

- Limit access to the SQLite database and its backups.
- Avoid logging payment secrets, bot tokens, or unnecessary personal data.
- Back up the database regularly if it contains important order or customer records.
- Test restoring a backup, not only creating one.
- Define a retention and deletion process appropriate to the data being stored and applicable legal requirements.

## Deployment checklist

- [ ] `.env` is not tracked by Git.
- [ ] Credentials are valid and can be rotated.
- [ ] Admin access checks have been reviewed.
- [ ] Payment status validation has been tested.
- [ ] Duplicate notification and retry scenarios have been tested.
- [ ] Failed fulfillment can be identified and handled.
- [ ] Database backup and restore have been tested.
- [ ] Logs do not expose secrets or unnecessary customer data.
- [ ] Dependencies are reviewed and updated deliberately.

## Responsible disclosure

If you find a security issue, avoid publishing credentials, customer information, or exploit details. Reproduce the issue safely, rotate any exposed secrets, and document the affected component and impact before making a fix.
