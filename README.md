# ControlPlane.ai

ControlPlane.ai is a policy-driven Responsible AI checker built for the Accenture Hackathon.

It sits between an AI model and the end user. A target AI generates a response, then ControlPlane.ai evaluates that output for performance, cost, responsibility, privacy, and safety. The system combines these signals into one transparent Trust Score and routes the result to:

- LOG
- AUTO_EDIT
- ESCALATE
- BLOCK

The prototype includes a FastAPI backend, a browser dashboard, configurable policies for different use cases, SQLite audit logging, and an optional live AI-as-a-judge integration through Groq or another OpenAI-compatible provider.
