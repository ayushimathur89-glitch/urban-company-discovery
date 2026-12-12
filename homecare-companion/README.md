# HomeCare Companion

A standalone AI-native home-service continuity MVP. Customers manually provide home profile and service history; OpenAI helps structure notes, generate cautious maintenance suggestions, and prepare a provider-neutral service brief.

## Scope and safeguards
- Does not book services, message Urban Company or providers, access customer accounts, or scrape Urban Company.
- Uses only user-provided information and general model knowledge.
- No address, phone, email, invoice, or booking document is requested.
- AI suggestions are editable general guidance, not inspections or confirmed maintenance requirements.
- Each browser creates a random private bearer key; the server stores a hash of that key as the data owner. Keep the browser's local storage intact to access the same workspace. This is lightweight anonymous access, not a full account/recovery system.
- Users can delete their server-side data from the app.

## Run locally
```bash
cd homecare-companion
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY=your_key
uvicorn app:app --reload
```
Open http://localhost:8000.

## Deploy on Render
1. Push this repository branch to GitHub.
2. In Render choose **New → Blueprint** and select this repository and branch.
3. Render reads `homecare-companion/render.yaml`; add `OPENAI_API_KEY` as a secret when prompted.
4. Confirm the PostgreSQL database is provisioned and the web service health check returns `/health`.
5. Open the generated HTTPS URL and test adding a service, interpreting it with AI, generating a plan, creating a reminder, and deleting data.

The Render blueprint uses a paid Starter web service and a paid PostgreSQL instance. Review the current Render pricing before provisioning. Never commit API keys.
