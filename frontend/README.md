# Frontend

React + TypeScript + Vite. Select a semester, edit questionnaires, start runs, track their progress and place unscheduled lessons.

## Local start

1. Install Node.js 20.19+ or 22.12+.
2. Run `npm install`.
3. Copy `.env.example` to `.env.local`.
4. Run `npm run dev`.

By default, `.env.example` loads the active semester from `VITE_API_BASE_URL` and sends the selected Excel files to `POST /api/runs`. Set `VITE_USE_MOCK_API=true` only for a local demo without the backend.

The backend must be running on port 8000. Start Redis and the worker as described in [the backend guide](../backend/HOWTO.md).