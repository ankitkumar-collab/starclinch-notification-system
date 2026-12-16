# Architecture

## Initial structure

- `backend/`: Django project and local SQLite configuration. Django is the API host for the eventual notification management system and is intended for Render deployment.
- `frontend/`: React application bundled by Vite. The frontend is intended for Vercel deployment.
- `docs/`: implementation notes for architecture, API contracts, and verification.

## Planned responsibilities

The browser app will handle website user flows, the administrator interface, and browser Web Push subscription. Django will own authentication-facing event intake, trigger/template configuration, permission checks, provider configuration, and delivery status. Provider adapters are planned for WhatsApp Cloud API sandbox, transactional email, and browser-only Web Push.

This initial scaffold has no business models, API endpoints, authentication flows, provider calls, or delivery behavior. Those will be implemented and documented in later phases. Android and iOS push are out of scope.

## Environment configuration

Local environment variable names are listed in `backend/.env.example` and `frontend/.env.example`. Their values are placeholders. Real credentials must be stored in local ignored `.env` files or deployment environment settings, never in Git.
