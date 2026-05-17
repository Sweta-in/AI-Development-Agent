# 🤖 Virtual Dev Pod — AI-Powered Autonomous Development System

An autonomous multi-agent system that executes a full **Software Development Life Cycle (SDLC)** from a plain-English requirement. Powered by Anthropic Claude, LangGraph orchestration, ChromaDB RAG memory, and a rich Streamlit frontend.

## Architecture Overview

Virtual Dev Pod orchestrates five specialised AI agents — **Business Analyst**, **System Architect**, **Developer**, **QA Engineer**, and **DevOps Engineer** — through a LangGraph state machine. Each agent reads from and writes to a shared ChromaDB vector store (RAG memory), ensuring every phase builds on the accumulated knowledge of prior phases. The Streamlit frontend provides real-time pipeline monitoring, artifact browsing, and full project download.

```
┌─────────────────────────────────────────────────────┐
│                  Streamlit Frontend                  │
│  New Project │ Live Pipeline │ Artifacts │ Settings  │
└──────────────────────┬──────────────────────────────┘
                       │
              ┌────────▼────────┐
              │   LangGraph     │
              │  Orchestrator   │
              └────────┬────────┘
                       │
    ┌──────┬───────┬───┴───┬───────┬────────┐
    │  BA  │  SA   │  Dev  │  QA   │ DevOps │
    │Agent │Agent  │Agent  │Agent  │ Agent  │
    └──┬───┴───┬───┴───┬───┴───┬───┴───┬────┘
       │       │       │       │       │
    ┌──▼───────▼───────▼───────▼───────▼──┐
    │         ChromaDB RAG Memory          │
    │   sdlc_artifacts │ uploaded_docs     │
    └──────────────────────────────────────┘
```

## Prerequisites

- **Python 3.11+**
- **pip** (latest)
- **git** (for automatic commit tracking)
- **Docker** (optional, for running generated projects)

## Setup

```bash
# 1. Clone the repository
git clone <repo-url> && cd dev_pod

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY (required)
# Optionally add OPENAI_API_KEY for embeddings

# 4. Run
python run.py
```

The Streamlit app will open at **http://localhost:8501**.

## How to Use

### 1. New Project (Page 01)
- Enter a **Project Name** and a **Requirement** in plain English.
- Optionally upload context documents (PDF, DOCX, TXT, MD, images).
- Adjust token budgets and model selection per phase.
- Click **🚀 Start Pipeline**.

### 2. Live Pipeline (Page 02)
- Watch each phase execute in real time with streaming logs.
- Phase cards show status (pending → running → done/failed).
- Token usage bars update live.
- Use **⏸ Pause & Review** between phases.
- Download all artifacts when complete.

### 3. Artifacts (Page 03)
- Browse generated user stories, architecture docs, code, tests, and deployment configs.
- Syntax-highlighted code viewer with file tree.
- Export stories to CSV, download individual files.

### 4. Settings (Page 04)
- Configure API keys, default models, ChromaDB path, output directory.
- Clear all projects or export settings.

## How RAG Memory Works

Each project gets two ChromaDB collections:

1. **`sdlc_artifacts`** — stores all generated outputs (user stories, architecture, code files, test results, deployment configs). Each artifact is tagged with its phase and type.
2. **`uploaded_docs`** — stores chunked user-uploaded documents (requirements docs, wireframes descriptions, existing API specs).

When an agent runs, it queries both collections for relevant context:
- The **BA Agent** retrieves uploaded requirement docs to inform story generation.
- The **SA Agent** retrieves stories + any uploaded architecture docs.
- The **Dev Agent** retrieves the file plan + previously generated files for dependency-aware coding.
- The **QA Agent** retrieves code files + acceptance criteria to generate targeted tests.
- The **DevOps Agent** retrieves the tech stack and architecture to generate appropriate infrastructure.

Context is always truncated to **3000 chars per chunk** to stay within token budgets.

## Token Cost Estimates

| Project Size | BA    | SA    | Dev     | QA    | DevOps | **Total** | **Est. Cost** |
|-------------|-------|-------|---------|-------|--------|-----------|---------------|
| Small       | 2,000 | 3,000 | 15,000  | 5,000 | 2,000  | 27,000    | ~$0.50        |
| Medium      | 4,000 | 6,000 | 40,000  | 10,000| 4,000  | 64,000    | ~$1.50        |
| Large       | 6,000 | 8,000 | 80,000  | 15,000| 6,000  | 115,000   | ~$3.00        |

*Estimates based on Claude model pricing. Actual costs depend on model selection and output complexity.*

## Extending: Adding a New Agent

1. Create `agents/my_agent.py` inheriting from `BaseAgent`.
2. Add a corresponding `Phase` enum value in `models/state.py`.
3. Define the Pydantic output schema in `models/schemas.py`.
4. Add the system prompt in `llm/prompts.py`.
5. Add the budget key in `.env` and `config.py`.
6. Wire the node into `orchestrator/graph.py`.
7. Add a tab in `frontend/pages/03_Artifacts.py`.

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ANTHROPIC_API_KEY not set` | Ensure `.env` file exists with a valid key |
| `ChromaDB permission error` | Check `CHROMA_PERSIST_DIR` path is writable |
| `Budget exceeded` | Increase token budgets in Settings or `.env` |
| `Git commit fails` | Ensure `git` is installed and on PATH |
| `Import errors` | Run `pip install -r requirements.txt` again |
| `Streamlit won't start` | Check port 8501 is free; try `--server.port=8502` |
| `LLM returns invalid JSON` | The system retries with fence-stripping; if persistent, try a different model |

## License

MIT
