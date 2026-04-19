import os

def create_file(path, content):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Created: {path}")

def main():
    base_dir = os.getcwd()
    services_dir = os.path.join(base_dir, "services")
    outputs_dir = os.path.join(base_dir, "outputs")

    os.makedirs(services_dir, exist_ok=True)
    os.makedirs(outputs_dir, exist_ok=True)
    print(f"Directories created: {services_dir}, {outputs_dir}")

    # 1. services/__init__.py
    create_file(os.path.join(services_dir, "__init__.py"), "")

    # 2. services/base_agent_service.py
    base_agent = '''import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from crewai import Agent, Task, LLM
import uvicorn

os.environ["OPENAI_API_KEY"] = "NA"
os.environ["OPENAI_API_BASE"] = "http://localhost:11434/v1"

app = FastAPI(title="Agent Service")

class RunRequest(BaseModel):
    context: str
    instruction: str = None

class RunResponse(BaseModel):
    output: str

def create_agent(role: str, goal: str, backstory: str, model: str = "deepseek-coder:6.7b"):
    llm = LLM(
        model=f"ollama/{model}",
        base_url="http://localhost:11434/v1",
        api_key="NA",
        temperature=0.5
    )
    return Agent(
        role=role,
        goal=goal,
        backstory=backstory,
        llm=llm,
        verbose=True
    )

def start_service(role: str, goal: str, backstory: str, default_prompt: str, port: int, model: str = "deepseek-coder:6.7b"):
    agent = create_agent(role, goal, backstory, model)
    
    @app.post("/run", response_model=RunResponse)
    async def run_agent(request: RunRequest):
        try:
            prompt = request.instruction if request.instruction else default_prompt
            full_prompt = f"{prompt}\\n\\nContext:\\n{request.context}"
            task = Task(description=full_prompt, expected_output=f"Output from {role}", agent=agent)
            result = task.execute_sync()
            return RunResponse(output=result.raw)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    # This file is not meant to be run directly; each service imports start_service
    pass
'''
    create_file(os.path.join(services_dir, "base_agent_service.py"), base_agent)

    # 3. researcher_service.py
    researcher = '''from base_agent_service import start_service

ROLE = "Researcher"
GOAL = "Conduct extensive research on the project idea and provide documented findings."
BACKSTORY = "You are a thorough researcher who leaves no stone unturned."
PROMPT = """Your task is to conduct thorough research on the given project idea. Provide a structured report in markdown that includes: market trends, existing solutions, key challenges, and recommended technologies. End with a summary of findings that can be used by a Business Analyst. Do not write code."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8001)
'''
    create_file(os.path.join(services_dir, "researcher_service.py"), researcher)

    # 4. ba_service.py
    ba = '''from base_agent_service import start_service

ROLE = "Business Analyst"
GOAL = "Create a Business Requirements Document (BRD) based on research findings."
BACKSTORY = "You translate business needs into functional requirements."
PROMPT = """Based on the context (including researcher findings), create a Business Requirements Document (BRD) in markdown. Include: functional requirements (user stories), non‑functional requirements, acceptance criteria, and a priority order (Must have / Should have / Could have). Use bullet points and clear sections."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8002)
'''
    create_file(os.path.join(services_dir, "ba_service.py"), ba)

    # 5. architect_service.py
    architect = '''from base_agent_service import start_service

ROLE = "Software Architect"
GOAL = "Create a System Design Document (SDD) and Architecture Diagram (AD) including infrastructure."
BACKSTORY = "You design scalable, secure systems."
PROMPT = """Using the BRD and context, produce a System Design Document (SDD) and an Architecture Diagram (described in text/mermaid). Include: tech stack (backend, frontend, database, infrastructure), API design (REST endpoints with request/response examples), database schema, security considerations, and deployment architecture. Output in markdown. Include a mermaid code block for the architecture diagram."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8003)
'''
    create_file(os.path.join(services_dir, "architect_service.py"), architect)

    # 6. pm_service.py
    pm = '''from base_agent_service import start_service

ROLE = "Project Manager"
GOAL = "Create a project plan with logical task sequences, task-to-agent assignments, and dependencies."
BACKSTORY = "You ensure projects are delivered on time and in order."
PROMPT = """Create a detailed project plan. Output a JSON array where each element has: "agent" (the agent role name exactly as in the agent list), "description" (a short description of the task). The tasks will be executed in the given order. Example:
[
  {"agent": "Principal Software Engineer", "description": "Create backend API with FastAPI and SQLite"},
  {"agent": "UI/UX Developer", "description": "Create React frontend"},
  {"agent": "Principal Software Engineer", "description": "Add authentication endpoints"}
]
If you prefer, you can output a numbered markdown list like:
1. Principal Software Engineer: Create backend API...
2. UI/UX Developer: Create React frontend...
The script will parse it. Do not include any extra commentary."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8004)
'''
    create_file(os.path.join(services_dir, "pm_service.py"), pm)

    # 7. pse_service.py
    pse = '''from base_agent_service import start_service

ROLE = "Principal Software Engineer"
GOAL = "Write the actual Python/FastAPI code based on BRD, SDD, and AD. Produce runnable code blocks."
BACKSTORY = "You write production‑ready code."
PROMPT = """Write the complete, runnable Python code for the backend API based on the SDD and BRD. Use FastAPI and SQLite (or as specified). Provide code blocks with filenames as comments (e.g., `# backend/main.py`). Include all necessary imports, error handling, and a `if __name__ == '__main__':` block. Ensure the code is syntactically correct and ready to run. Do not include placeholder comments like '# your code here'."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8005)
'''
    create_file(os.path.join(services_dir, "pse_service.py"), pse)

    # 8. uiux_service.py
    uiux = '''from base_agent_service import start_service

ROLE = "UI/UX Developer"
GOAL = "Implement the frontend code (React, HTML, CSS) based on the API spec and designs."
BACKSTORY = "You turn designs into responsive web apps."
PROMPT = """Using the API specification (from the Architect) and the design from UI/UX Designer, implement a React frontend. Provide complete files: `App.js`, `api.js`, `components/TaskList.js`, etc. Use filenames as comments in the first line of each code block (e.g., `// frontend/src/App.js`). Include instructions to run the frontend (npm install, npm start). Ensure the frontend consumes the backend API endpoints."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8006)
'''
    create_file(os.path.join(services_dir, "uiux_service.py"), uiux)

    # 9. qa_service.py
    qa = '''from base_agent_service import start_service

ROLE = "QA Automation Engineer"
GOAL = "Write automated tests and execute them. Report bugs."
BACKSTORY = "You catch bugs early and often."
PROMPT = """Write automated tests (pytest for backend, Jest for frontend) based on the BRD and SDD. Provide code blocks with filenames. Include a test plan and instructions to run the tests. After running (simulated), report any bugs in a structured format: bug ID, description, severity, steps to reproduce. If no bugs, output 'NO BUGS FOUND'."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8007)
'''
    create_file(os.path.join(services_dir, "qa_service.py"), qa)

    # 10. tech_writer_service.py
    tech_writer = '''from base_agent_service import start_service

ROLE = "Technical Writer"
GOAL = "Create user manuals, API docs, and final system documentation."
BACKSTORY = "You make complex systems understandable."
PROMPT = """Create final documentation: user manual (how to install, configure, use the application), API reference (endpoints, parameters, responses), and developer guide (how to extend). Output in markdown. Include code snippets where helpful."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8008)
'''
    create_file(os.path.join(services_dir, "tech_writer_service.py"), tech_writer)

    # 11. summarizer_service.py
    summarizer = '''from base_agent_service import start_service

ROLE = "Summarizer"
GOAL = "Condense long text into a concise summary (500-800 words) preserving key points."
BACKSTORY = "You extract essential information from lengthy documents."
PROMPT = """Summarize the following text in 500-800 words, keeping all key points (requirements, decisions, technologies, architecture, tasks). Output only the summary, no extra commentary."""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8099)
'''
    create_file(os.path.join(services_dir, "summarizer_service.py"), summarizer)

    # 12. orchestrator.py
    orchestrator = '''import os
import json
import requests
from datetime import datetime

SERVICES = {
    "researcher": "http://localhost:8001/run",
    "summarizer": "http://localhost:8099/run",
    "ba": "http://localhost:8002/run",
    "architect": "http://localhost:8003/run",
    "pm": "http://localhost:8004/run",
    "pse": "http://localhost:8005/run",
    "uiux": "http://localhost:8006/run",
    "qa": "http://localhost:8007/run",
    "tech_writer": "http://localhost:8008/run",
}

def call_service(service_name, context, instruction=None, timeout=300):
    url = SERVICES[service_name]
    payload = {"context": context}
    if instruction:
        payload["instruction"] = instruction
    resp = requests.post(url, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()["output"]

def save_output(filename, content, folder="outputs"):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"💾 Saved {path}")

def main():
    idea = input("Enter your project idea: ")
    context = f"Project Idea: {idea}\\n\\n"

    # 1. Researcher
    print("\\n🔍 Calling Researcher...")
    research = call_service("researcher", context)
    save_output("01_researcher_raw.md", research)
    context += f"\\n\\n--- Researcher Output ---\\n{research}\\n"

    # 2. Summarize research
    print("📝 Summarizing research...")
    research_summary = call_service("summarizer", research)
    save_output("02_research_summary.md", research_summary)
    context += f"\\n\\n--- Research Summary ---\\n{research_summary}\\n"

    # 3. Business Analyst
    print("📋 Calling Business Analyst...")
    ba_output = call_service("ba", context)
    save_output("03_ba_raw.md", ba_output)
    context += f"\\n\\n--- BA Output ---\\n{ba_output}\\n"

    # 4. Summarize BRD
    print("📝 Summarizing BRD...")
    brd_summary = call_service("summarizer", ba_output)
    save_output("04_brd_summary.md", brd_summary)
    context += f"\\n\\n--- BRD Summary ---\\n{brd_summary}\\n"

    # 5. Software Architect
    print("🏗️ Calling Architect...")
    arch_output = call_service("architect", context)
    save_output("05_architect_raw.md", arch_output)
    context += f"\\n\\n--- Architect Output ---\\n{arch_output}\\n"

    # 6. Summarize SDD
    print("📝 Summarizing SDD...")
    sdd_summary = call_service("summarizer", arch_output)
    save_output("06_sdd_summary.md", sdd_summary)
    context += f"\\n\\n--- SDD Summary ---\\n{sdd_summary}\\n"

    # 7. Project Manager (uses only summaries)
    print("📅 Calling Project Manager...")
    pm_context = f"Project Idea: {idea}\\nResearch Summary: {research_summary}\\nBRD Summary: {brd_summary}\\nSDD Summary: {sdd_summary}"
    pm_output = call_service("pm", pm_context)
    save_output("07_pm_raw.md", pm_output)
    context += f"\\n\\n--- PM Output ---\\n{pm_output}\\n"

    # Parse tasks
    tasks = []
    try:
        tasks = json.loads(pm_output)
    except:
        lines = pm_output.split('\\n')
        for line in lines:
            import re
            match = re.match(r'^\\s*\\d+\\.\\s*([^:]+):\\s*(.*)$', line)
            if match:
                agent = match.group(1).strip()
                desc = match.group(2).strip()
                tasks.append({"agent": agent, "description": desc})
    if not tasks:
        print("⚠️ Could not parse project plan. Exiting.")
        return
    print(f"📋 Parsed {len(tasks)} tasks.")

    # 8. Execute tasks in order
    for idx, task in enumerate(tasks, 1):
        agent_role = task["agent"]
        description = task["description"]
        service_key = agent_role.lower().replace(" ", "_")
        if service_key not in SERVICES:
            print(f"❌ No service for '{agent_role}'. Skipping task {idx}.")
            continue
        print(f"\\n⚙️ Running task {idx}: {agent_role} – {description[:80]}...")
        output = call_service(service_key, context, instruction=description)
        save_output(f"{idx:02d}_{service_key}_task.md", output)
        context += f"\\n\\n--- {agent_role} Task {idx} ---\\n{output}\\n"

    # 9. QA loop
    if "qa" in SERVICES:
        print("\\n🔁 Starting QA loop (max 3 iterations)...")
        max_iter = 3
        for iteration in range(1, max_iter+1):
            print(f"🔄 QA Iteration {iteration}")
            qa_output = call_service("qa", context)
            save_output(f"qa_iteration_{iteration}.md", qa_output)
            context += f"\\n\\n--- QA Iteration {iteration} ---\\n{qa_output}\\n"
            if "NO BUGS FOUND" in qa_output.upper():
                print("✅ No bugs found. Exiting QA loop.")
                break
            else:
                print("🐛 Bugs found. Running PSE to fix...")
                fix_output = call_service("pse", context, instruction=f"Fix these bugs: {qa_output}")
                save_output(f"pse_fix_iteration_{iteration}.md", fix_output)
                context += f"\\n\\n--- PSE Fix {iteration} ---\\n{fix_output}\\n"
        else:
            print(f"⚠️ Reached max QA iterations ({max_iter}).")

    # 10. Technical Writer
    if "tech_writer" in SERVICES:
        print("\\n📚 Generating final documentation...")
        doc = call_service("tech_writer", context)
        save_output("final_documentation.md", doc)
        context += f"\\n\\n--- Final Documentation ---\\n{doc}\\n"

    save_output("full_context.md", context)
    print("\\n" + "="*60)
    print("✅ Orchestration complete! All outputs saved in 'outputs' folder.")
    print("="*60)

if __name__ == "__main__":
    main()
'''
    create_file(os.path.join(base_dir, "orchestrator.py"), orchestrator)

    # 13. requirements.txt
    requirements = """fastapi==0.115.0
uvicorn==0.30.0
crewai==0.80.0
requests==2.32.0
python-dotenv==1.0.0
"""
    create_file(os.path.join(base_dir, "requirements.txt"), requirements)

    # 14. run_all_services.bat
    batch = '''@echo off
start "Researcher" cmd /c "cd services && python researcher_service.py"
start "Business Analyst" cmd /c "cd services && python ba_service.py"
start "Architect" cmd /c "cd services && python architect_service.py"
start "Project Manager" cmd /c "cd services && python pm_service.py"
start "PSE" cmd /c "cd services && python pse_service.py"
start "UI/UX" cmd /c "cd services && python uiux_service.py"
start "QA" cmd /c "cd services && python qa_service.py"
start "Tech Writer" cmd /c "cd services && python tech_writer_service.py"
start "Summarizer" cmd /c "cd services && python summarizer_service.py"
echo All services started. Close each window to stop.
pause
'''
    create_file(os.path.join(base_dir, "run_all_services.bat"), batch)

    print("\n✅ All files created successfully!")
    print("Next steps:")
    print("1. Activate your virtual environment: .venv\\Scripts\\Activate")
    print("2. Install dependencies: pip install -r requirements.txt")
    print("3. Ensure Ollama is running: ollama serve")
    print("4. Double-click run_all_services.bat to start all services")
    print("5. In another terminal, run: python orchestrator.py")

if __name__ == "__main__":
    main()