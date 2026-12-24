# Frontend

React + TypeScript + Vite. First-week dispatcher page: select a semester, choose input Excel files, validate names and sizes, and display loading/error states.

## Local start

1. Install Node.js 20.19+ or 22.12+.
2. Run `npm install`.
3. Copy `.env.example` to `.env.local`.
4. Run `npm run dev`.

By default, `.env.example` enables a visible demo semester and local file-checking mode. Set `VITE_USE_MOCK_API=false` to request semesters from `VITE_API_BASE_URL`.

The `POST /api/runs` adapter is wired to the current multipart contract. In demo mode it does not pretend a run was submitted. The run route is currently a backend stub and will return 501 until Backend 3 implements it.