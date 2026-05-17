"""Validation script - checks that all modules import correctly."""
from __future__ import annotations

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

results = []

def check(name, import_fn):
    try:
        import_fn()
        results.append((name, "OK"))
        print(f"  [PASS] {name}")
    except Exception as e:
        results.append((name, f"FAIL: {e}"))
        print(f"  [FAIL] {name}: {e}")

print("Validating module imports...\n")

check("config", lambda: __import__("config"))
check("models.state", lambda: __import__("models.state", fromlist=["PodState", "Phase", "create_initial_state"]))
check("models.schemas", lambda: __import__("models.schemas", fromlist=["UserStory", "BAOutput", "ArchitectureOutput"]))
check("llm.prompts", lambda: __import__("llm.prompts", fromlist=["SYSTEM_BA", "SYSTEM_SA"]))
check("llm.router", lambda: __import__("llm.router", fromlist=["LLMRouter", "BudgetExceededError"]))
check("memory.rag", lambda: __import__("memory.rag", fromlist=["PodMemory"]))
check("tools.code_executor", lambda: __import__("tools.code_executor", fromlist=["CodeExecutor"]))
check("tools.file_writer", lambda: __import__("tools.file_writer", fromlist=["FileWriter"]))
check("tools.git_manager", lambda: __import__("tools.git_manager", fromlist=["GitManager"]))
check("agents.base_agent", lambda: __import__("agents.base_agent", fromlist=["BaseAgent"]))
check("agents.ba_agent", lambda: __import__("agents.ba_agent", fromlist=["BAAgent"]))
check("agents.sa_agent", lambda: __import__("agents.sa_agent", fromlist=["SAAgent"]))
check("agents.dev_agent", lambda: __import__("agents.dev_agent", fromlist=["DevAgent"]))
check("agents.qa_agent", lambda: __import__("agents.qa_agent", fromlist=["QAAgent"]))
check("agents.devops_agent", lambda: __import__("agents.devops_agent", fromlist=["DevOpsAgent"]))
check("orchestrator.graph", lambda: __import__("orchestrator.graph", fromlist=["build_graph", "run_pipeline"]))

print(f"\n{'='*50}")
passed = sum(1 for _, s in results if s == "OK")
failed = sum(1 for _, s in results if s != "OK")
print(f"Results: {passed} passed, {failed} failed out of {len(results)} modules")

if failed:
    print("\nFailed modules:")
    for name, status in results:
        if status != "OK":
            print(f"  - {name}: {status}")
    sys.exit(1)
else:
    print("All modules import successfully!")
