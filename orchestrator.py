import os
import sys
import json
import re
import asyncio
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from datetime import datetime
from typing import Optional, List, Tuple, Dict, Any

# ============================================================
# FORCE LOCAL OLLAMA – MUST BE FIRST
# ============================================================
os.environ["OPENAI_API_KEY"] = "ollama"
os.environ["OPENAI_BASE_URL"] = "http://localhost:11434/v1"
os.environ["OLLAMA_KEEP_ALIVE"] = "-1"
os.environ.pop("OPENAI_API_TYPE", None)

# ============================================================
# CONFIGURATION
# ============================================================
SERVICES = {
    "planning": "http://localhost:8000/run",
    "pse": "http://localhost:8005/run",
    "uiux": "http://localhost:8006/run",
    "qa": "http://localhost:8007/run",
}

STATE_FILE = "orchestration_state.json"
CONTEXT_FILE = "orchestration_context.md"
BASE_OUTPUT_DIR = "outputs"
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_FOLDER = os.path.join(BASE_OUTPUT_DIR, RUN_ID)

STEPS = [
    {"name": "researcher", "task_type": "research", "output_file": "01_researcher_raw.md", "needs_summary": True, "summary_file": "02_research_summary.md"},
    {"name": "ba", "task_type": "ba", "output_file": "03_ba_raw.md", "needs_summary": True, "summary_file": "04_brd_summary.md"},
    {"name": "architect", "task_type": "architect", "output_file": "05_architect_raw.md", "needs_summary": True, "summary_file": "06_sdd_summary.md"},
    {"name": "pm", "task_type": "pm", "output_file": "07_pm_raw.md", "needs_summary": False},
]

NATURAL_ROLES = [
    "Principal Software Engineer",
    "UI/UX Developer",
    "QA Automation Engineer",
    "Technical Writer",
    "Business Analyst",
    "Software Architect",
    "Project Manager",
    "Researcher",
]

ROLE_TO_SERVICE = {
    "principal software engineer": "pse",
    "ui/ux developer": "uiux",
    "qa automation engineer": "qa",
    "technical writer": "tech_writer",
    "business analyst": "ba",
    "software architect": "architect",
    "project manager": "pm",
    "researcher": "researcher",
    "backend developer": "pse",
    "frontend developer": "uiux",
    "database administrator": "pse",
    "devops engineer": "pse",
    "security specialist": "pse",
}

TASK_TO_MODEL = {
    "research": "qwen2.5-coder:7b",
    "ba": "qwen2.5-coder:7b",
    "architect": "qwen2.5-coder:7b",
    "pm": "qwen2.5-coder:7b",
    "tech_writer": "qwen2.5-coder:7b",
    "summarizer": "qwen2.5-coder:7b",
}

# ============================================================
# STATE MANAGEMENT
# ============================================================
def load_state() -> Optional[Dict]:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        if "completed_steps" in state:
            state["completed_steps"] = set(state["completed_steps"])
        if "tasks" in state and state["tasks"]:
            state["tasks"] = [tuple(t) for t in state["tasks"]]
        return state
    return None

def save_state(step_name: str, completed_steps: set, tasks: Optional[List[Tuple]] = None, task_index: Optional[int] = None):
    completed_list = list(completed_steps)
    state = {
        "last_step": step_name,
        "completed_steps": completed_list,
        "task_index": task_index
    }
    if tasks is not None:
        state["tasks"] = [[agent, desc] for agent, desc in tasks]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

def delete_state():
    for f in [STATE_FILE, CONTEXT_FILE]:
        if os.path.exists(f):
            os.remove(f)

def save_context(context: str):
    with open(CONTEXT_FILE, "w", encoding="utf-8") as f:
        f.write(context)

def load_context() -> Optional[str]:
    if os.path.exists(CONTEXT_FILE):
        with open(CONTEXT_FILE, "r", encoding="utf-8") as f:
            return f.read()
    return None

def save_output(filename: str, content: str):
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    path = os.path.join(OUTPUT_FOLDER, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"💾 Saved {path}")

# ============================================================
# ASYNC SERVICE CALLS WITH BROADER RETRIES
# ============================================================
def is_retryable_exception(exception):
    return isinstance(exception, (httpx.TimeoutException, httpx.HTTPStatusError, httpx.ConnectError))

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=60), retry=retry_if_exception_type((httpx.TimeoutException, httpx.HTTPStatusError, httpx.ConnectError)))
async def call_planning(task_type: str, context: str, instruction: Optional[str] = None, timeout: int = 7200):
    url = SERVICES["planning"]
    payload = {
        "task_type": task_type,
        "context": context,
    }
    if instruction:
        payload["instruction"] = instruction
    if task_type in TASK_TO_MODEL:
        payload["model"] = TASK_TO_MODEL[task_type]
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()["output"]

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=60), retry=retry_if_exception_type((httpx.TimeoutException, httpx.HTTPStatusError, httpx.ConnectError)))
async def call_code_agent(service_name: str, context: str, instruction: Optional[str] = None, timeout: int = 3600):
    url = SERVICES[service_name]
    payload = {"context": context}
    if instruction:
        payload["instruction"] = instruction
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()["output"]

# ============================================================
# ROLLING SUMMARIZER WITH TOKEN LIMIT
# ============================================================
async def rolling_summarize(context: str, new_content: str, step_name: str) -> str:
    """Combine existing context with new content, truncate to ~8000 chars, then summarize."""
    combined = f"{context}\n\n--- New {step_name} Output ---\n{new_content}"
    # Enforce token limit: 8000 characters ~ 2000 tokens (adjust as needed)
    max_chars = 8000
    if len(combined) > max_chars:
        combined = combined[:max_chars] + "\n...[truncated due to length]"
    instruction = "Combine the existing project state with the new output into a single, concise state summary (max 800 words). Preserve all key decisions, requirements, and constraints. Do not repeat the previous text verbatim; synthesize."
    summary = await call_planning("summarizer", combined, instruction=instruction, timeout=7200)
    return summary

# ============================================================
# HELPER FUNCTIONS
# ============================================================
def normalize_role(role: str) -> Optional[str]:
    role_lower = role.lower().strip()
    # Exact match first
    if role_lower in ROLE_TO_SERVICE:
        return ROLE_TO_SERVICE[role_lower]
    # Try without common suffixes (fallback)
    for suffix in [" engineer", " developer", " specialist", " expert", " administrator"]:
        if role_lower.endswith(suffix):
            trimmed = role_lower[:-len(suffix)].strip()
            if trimmed in ROLE_TO_SERVICE:
                return ROLE_TO_SERVICE[trimmed]
    return None

def parse_project_plan(plan_output: str) -> List[Tuple[str, str]]:
    tasks = []
    
    # Try to find a JSON array
    json_patterns = [
        r'```json\s*(\[\s*\{.*?\}\s*\])\s*```',
        r'(\[\s*\{.*?\}\s*\])',
    ]
    
    for pattern in json_patterns:
        match = re.search(pattern, plan_output, re.DOTALL)
        if match:
            json_str = match.group(1)
            try:
                data = json.loads(json_str)
                if isinstance(data, list):
                    for item in data:
                        agent = item.get("agent") or item.get("role") or item.get("name")
                        desc = item.get("description") or item.get("task") or item.get("details")
                        if agent and desc:
                            tasks.append((str(agent).strip(), str(desc).strip()))
                    if tasks:
                        print(f"✅ Parsed {len(tasks)} tasks from JSON")
                        return tasks
            except Exception as e:
                print(f"⚠️ JSON parsing error: {e}")
                continue
    
    # Fallback: numbered list
    for line in plan_output.split('\n'):
        line = line.strip()
        if not line:
            continue
        match = re.match(r'^\s*[\d\.\)\-]+\s*([^:：\-–—]+)[:：\-–—\s]+(.+)$', line)
        if match:
            agent = match.group(1).strip()
            desc = match.group(2).strip()
            if agent and desc:
                tasks.append((agent, desc))
    
    # Last resort: any line with colon
    if not tasks:
        for line in plan_output.split('\n'):
            if ':' in line and len(line) > 10:
                parts = line.split(':', 1)
                if len(parts) == 2:
                    agent = parts[0].strip()
                    desc = parts[1].strip()
                    if agent and desc and len(agent) < 80:
                        tasks.append((agent, desc))
    
    if tasks:
        print(f"✅ Parsed {len(tasks)} tasks using fallback methods")
        return tasks
    
    print("⚠️ Could not extract any tasks from PM output")
    print("   First 300 chars of PM output:")
    print(plan_output[:300])
    return []

# ============================================================
# MAIN ORCHESTRATION
# ============================================================
async def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    print(f"📁 Run ID: {RUN_ID} | Outputs: {OUTPUT_FOLDER}")

    state = load_state()
    if state:
        print(f"🔄 Previous run found (last step: {state['last_step']}).")
        resume = input("Resume from where it left off? (y/n): ").strip().lower()
        if resume == 'y':
            context = load_context()
            if context is None:
                print("❌ Context file missing. Starting fresh.")
                context = None
            else:
                completed_steps = set(state.get("completed_steps", []))
                tasks = state.get("tasks")
                task_index = state.get("task_index", 0)
                print(f"✅ Resuming. Completed steps: {', '.join(completed_steps)}")
        else:
            delete_state()
            context = None
    else:
        context = None

    if context is None:
        # Input validation
        while True:
            idea = input("Enter your project idea (10-500 characters): ").strip()
            if len(idea) < 10:
                print("Project idea too short (min 10 characters). Please be more specific.")
            elif len(idea) > 500:
                print("Project idea too long (max 500 characters). Please shorten.")
            else:
                break
        context = f"Project Idea: {idea}\n\n"
        save_context(context)
        completed_steps = set()
        tasks = None
        task_index = 0
        save_state("start", completed_steps)
    else:
        completed_steps = set(state.get("completed_steps", []))
        tasks = state.get("tasks")
        task_index = state.get("task_index", 0)

    # ===== FIXED STEPS =====
    for step in STEPS:
        step_name = step["name"]
        if step_name in completed_steps:
            print(f"⏭️ Skipping already completed step: {step_name}")
            continue

        print(f"\n🔍 Running {step_name.capitalize()}...")
        task_type = step["task_type"]

        if step_name == "pm":
            available_agents = "\n- ".join(NATURAL_ROLES)
            pm_context = context + f"\n\n--- Available Agents (use EXACT these role names) ---\n- {available_agents}\n"
            instruction = """Create a valid JSON project plan as a list of tasks.
Output **ONLY** a JSON array in this exact format. No explanations, no markdown, no extra text before or after the JSON.

Example:
[
  {"agent": "Principal Software Engineer", "description": "Implement the backend API with FastAPI including user authentication and task CRUD operations."},
  {"agent": "UI/UX Developer", "description": "Create a responsive React frontend with login page and task management interface."},
  {"agent": "QA Automation Engineer", "description": "Write comprehensive pytest tests for all backend endpoints and frontend components."}
]

Rules:
- Use **exact** agent names from the "Available Agents" list above.
- Each task must have "agent" and "description" fields.
- Make descriptions clear, specific, and actionable.
- Order tasks logically (dependencies first).
- Do not add any other text outside the JSON array."""
            output = await call_planning(task_type, pm_context, instruction=instruction, timeout=7200)
        else:
            output = await call_planning(task_type, context, timeout=7200)

        save_output(step["output_file"], output)

        if step.get("needs_summary"):
            print(f"📝 Summarizing {step_name}...")
            context = await rolling_summarize(context, output, step_name)
            save_output(step["summary_file"], context)
            save_context(context)
        else:
            context += f"\n\n--- {step_name.capitalize()} Output ---\n{output}\n"
            save_context(context)

        completed_steps.add(step_name)
        save_state(step_name, completed_steps, tasks, task_index)

        if step_name == "pm":
            tasks = parse_project_plan(output)
            if not tasks:
                print("⚠️ Could not parse project plan. Exiting.")
                delete_state()
                return
            print(f"📋 Parsed {len(tasks)} tasks.")
            save_state("pm", completed_steps, tasks, 0)

    # ===== DYNAMIC TASKS =====
    if not tasks:
        print("⚠️ No tasks generated. Exiting.")
        delete_state()
        return

    start_idx = task_index if task_index is not None else 0
    for idx, (agent_role, description) in enumerate(tasks[start_idx:], start=start_idx):
        # Skip deployment-related tasks (local deployment not implemented)
        deploy_keywords = ["deploy", "aws", "gcp", "cloud", "deployment", "kubernetes", "docker", "heroku", "azure"]
        if any(keyword in description.lower() for keyword in deploy_keywords):
            print(f"⏭️ Skipping deployment task {idx+1} (local deployment not implemented)")
            continue

        service_key = normalize_role(agent_role)
        if service_key is None or service_key not in SERVICES:
            if service_key is None:
                print(f"⚠️ Unknown agent role '{agent_role}'. Skipping task {idx+1}.")
            else:
                print(f"ℹ️ Skipping planning agent '{agent_role}' (handled earlier).")
            continue

        task_step_name = f"task_{idx+1}_{service_key}"
        if task_step_name in completed_steps:
            print(f"⏭️ Skipping already completed task {idx+1}")
            continue

        print(f"\n⚙️ Running task {idx+1}: {agent_role} – {description[:80]}...")
        if service_key in ("pse", "uiux"):
            output = await call_code_agent(service_key, context, instruction=description, timeout=3600)
            save_output(f"{idx+1:02d}_{service_key}_task_raw.md", output)
            code_summary = await call_planning("summarizer", output, instruction="Summarize the key functionality and structure of this code in 250-350 words.", timeout=600)
            save_output(f"{idx+1:02d}_{service_key}_task_summary.md", code_summary)
            context = await rolling_summarize(context, code_summary, f"{agent_role} Code")
            save_context(context)
        else:
            output = await call_code_agent(service_key, context, instruction=description, timeout=3600)
            save_output(f"{idx+1:02d}_{service_key}_task.md", output)
            agent_summary = await call_planning("summarizer", output, instruction="Summarize this output in 200-300 words.", timeout=600)
            context = await rolling_summarize(context, agent_summary, agent_role)
            save_context(context)

        completed_steps.add(task_step_name)
        save_state(f"task_{idx+1}", completed_steps, tasks, idx+1)

    # ===== QA LOOP (structured JSON parsing) =====
    qa_already_ran = any("qa" in t[0].lower() for t in tasks)
    if not qa_already_ran and "qa" in SERVICES:
        print("\n🔁 Starting QA loop (max 3 iterations)...")
        max_iter = 3
        for iteration in range(1, max_iter + 1):
            if f"qa_iteration_{iteration}" in completed_steps:
                continue
            print(f"🔄 QA Iteration {iteration}")
            qa_output = await call_code_agent("qa", context, timeout=3600)
            save_output(f"qa_iteration_{iteration}.md", qa_output)

            # Try to parse JSON output
            try:
                # Look for JSON object in the output
                json_match = re.search(r'\{.*\}', qa_output, re.DOTALL)
                if json_match:
                    result = json.loads(json_match.group())
                    if result.get("status") == "pass" or "no bugs" in result.get("status", "").lower():
                        print("✅ No bugs found. QA loop completed.")
                        context = await rolling_summarize(context, qa_output, "QA Report (no bugs)")
                        save_context(context)
                        completed_steps.add(f"qa_iteration_{iteration}")
                        save_state(f"qa_iteration_{iteration}", completed_steps, tasks, None)
                        break
                    else:
                        print("🐛 Bugs found. Running PSE to fix...")
                        bug_list = result.get("bugs", [])
                        fix_output = await call_code_agent("pse", context, instruction=f"Fix the following bugs: {json.dumps(bug_list)}", timeout=3600)
                        save_output(f"pse_fix_iteration_{iteration}.md", fix_output)
                        fix_summary = await call_planning("summarizer", fix_output, instruction="Summarize the fixes made in response to QA findings in 200 words.", timeout=600)
                        context = await rolling_summarize(context, fix_summary, f"PSE Fix iteration {iteration}")
                        save_context(context)
                        completed_steps.add(f"qa_iteration_{iteration}")
                        completed_steps.add(f"pse_fix_iteration_{iteration}")
                        save_state(f"qa_iteration_{iteration}", completed_steps, tasks, None)
                else:
                    # Fallback to string matching
                    success_phrases = ["no bugs found", "no issues found", "all tests pass", "no defects", "successful"]
                    if any(phrase in qa_output.lower() for phrase in success_phrases):
                        print("✅ No bugs found (string match). QA loop completed.")
                        context = await rolling_summarize(context, qa_output, "QA Report (no bugs)")
                        save_context(context)
                        completed_steps.add(f"qa_iteration_{iteration}")
                        save_state(f"qa_iteration_{iteration}", completed_steps, tasks, None)
                        break
                    else:
                        print("🐛 Bugs found (fallback). Running PSE to fix...")
                        fix_output = await call_code_agent("pse", context, instruction=f"Fix the bugs reported: {qa_output}", timeout=3600)
                        save_output(f"pse_fix_iteration_{iteration}.md", fix_output)
                        fix_summary = await call_planning("summarizer", fix_output, instruction="Summarize the fixes made in response to QA findings in 200 words.", timeout=600)
                        context = await rolling_summarize(context, fix_summary, f"PSE Fix iteration {iteration}")
                        save_context(context)
                        completed_steps.add(f"qa_iteration_{iteration}")
                        completed_steps.add(f"pse_fix_iteration_{iteration}")
                        save_state(f"qa_iteration_{iteration}", completed_steps, tasks, None)
            except Exception as e:
                print(f"⚠️ JSON parsing error in QA output: {e}. Falling back to string matching.")
                # Fallback to string matching
                success_phrases = ["no bugs found", "no issues found", "all tests pass", "no defects", "successful"]
                if any(phrase in qa_output.lower() for phrase in success_phrases):
                    print("✅ No bugs found (string match). QA loop completed.")
                    context = await rolling_summarize(context, qa_output, "QA Report (no bugs)")
                    save_context(context)
                    completed_steps.add(f"qa_iteration_{iteration}")
                    save_state(f"qa_iteration_{iteration}", completed_steps, tasks, None)
                    break
                else:
                    print("🐛 Bugs found (fallback). Running PSE to fix...")
                    fix_output = await call_code_agent("pse", context, instruction=f"Fix the bugs reported: {qa_output}", timeout=3600)
                    save_output(f"pse_fix_iteration_{iteration}.md", fix_output)
                    fix_summary = await call_planning("summarizer", fix_output, instruction="Summarize the fixes made in response to QA findings in 200 words.", timeout=600)
                    context = await rolling_summarize(context, fix_summary, f"PSE Fix iteration {iteration}")
                    save_context(context)
                    completed_steps.add(f"qa_iteration_{iteration}")
                    completed_steps.add(f"pse_fix_iteration_{iteration}")
                    save_state(f"qa_iteration_{iteration}", completed_steps, tasks, None)
        else:
            print("⚠️ Reached maximum QA iterations.")

    # ===== TECHNICAL WRITER =====
    if "tech_writer" not in [t[0].lower() for t in tasks] and "tech_writer" not in completed_steps:
        print("\n📚 Generating final documentation...")
        doc = await call_planning("tech_writer", context, timeout=7200)
        save_output("final_documentation.md", doc)
        doc_summary = await call_planning("summarizer", doc, instruction="Summarize the final documentation in 300 words.", timeout=600)
        context = await rolling_summarize(context, doc_summary, "Final Documentation")
        save_context(context)
        completed_steps.add("tech_writer")
        save_state("tech_writer", completed_steps, tasks, None)

    # ===== FINAL SUMMARY =====
    print("\n📋 Generating final project summary...")
    final_summary = await call_planning("summarizer", context, instruction="Produce a comprehensive final project summary (max 1000 words) covering all decisions, code, tests, and documentation.", timeout=7200)
    save_output("00_final_project_summary.md", final_summary)
    save_output("full_context.md", context)

    delete_state()
    print("\n" + "="*70)
    print(f"✅ Orchestration completed successfully!")
    print(f"   Run ID: {RUN_ID}")
    print(f"   All outputs saved in: {OUTPUT_FOLDER}")
    print("="*70)

if __name__ == "__main__":
    asyncio.run(main())