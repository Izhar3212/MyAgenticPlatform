import os
import subprocess
import shutil
import sys
import re
import json
import time
import tempfile
from datetime import datetime
from crewai import Agent, Task, LLM
from github import Github
import questionary

# ============================================================
# FORCE OLLAMA – PREVENT ANY OPENAI CALLS
# ============================================================
os.environ["OPENAI_API_KEY"] = "NA"
os.environ["OPENAI_API_BASE"] = "http://localhost:11434/v1"

# ============================================================
# CONFIGURATION
# ============================================================
GITHUB_TOKEN = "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"   # REPLACE with your token
BASE_PROJECTS_DIR = "orchestrated_projects_v2"
MAX_QA_ITERATIONS = 3
MAX_CODE_FIX_ITERATIONS = 3
USE_FLAKE8 = True   # Set to False if you don't want flake8

# Maximum characters for context sent to Project Manager (to avoid overflow)
PM_CONTEXT_LIMIT = 4000

# ============================================================
# AGENT LIBRARY (with goals, backstories, phases – phases used as fallback)
# ============================================================
AGENT_LIBRARY = {
    "Researcher": {
        "goal": "Conduct extensive research on the project idea and provide documented findings.",
        "backstory": "You are a thorough researcher who leaves no stone unturned.",
        "phase": 1,
        "prompt": """Your task is to conduct thorough research on the given project idea. Provide a structured report in markdown that includes: market trends, existing solutions, key challenges, and recommended technologies. End with a summary of findings that can be used by a Business Analyst. Do not write code."""
    },
    "Business Analyst": {
        "goal": "Create a Business Requirements Document (BRD) based on research findings.",
        "backstory": "You translate business needs into functional requirements.",
        "phase": 2,
        "prompt": """Based on the Researcher's findings, create a Business Requirements Document (BRD) in markdown. Include: functional requirements (user stories), non‑functional requirements, acceptance criteria, and a priority order (Must have / Should have / Could have). Use bullet points and clear sections."""
    },
    "Software Architect": {
        "goal": "Create a System Design Document (SDD) and Architecture Diagram (AD) including infrastructure.",
        "backstory": "You design scalable, secure systems.",
        "phase": 3,
        "prompt": """Using the BRD, produce a System Design Document (SDD) and an Architecture Diagram (described in text/mermaid). Include: tech stack (backend, frontend, database, infrastructure), API design (REST endpoints with request/response examples), database schema, security considerations, and deployment architecture. Output in markdown. Include a mermaid code block for the architecture diagram."""
    },
    "Project Manager": {
        "goal": "Create a project plan with logical task sequences, task-to-agent assignments, and dependencies.",
        "backstory": "You ensure projects are delivered on time and in order.",
        "phase": 4,
        "prompt": """Create a detailed project plan. Output a JSON array where each element has: "agent" (the agent role name exactly as in the agent list), "description" (a short description of the task). The tasks will be executed in the given order. Example:
[
  {"agent": "Principal Software Engineer", "description": "Create backend API with FastAPI and SQLite"},
  {"agent": "UI/UX Developer", "description": "Create React frontend"},
  {"agent": "Principal Software Engineer", "description": "Add authentication endpoints"}
]
If you prefer, you can output a numbered markdown list like:
1. Principal Software Engineer: Create backend API...
2. UI/UX Developer: Create React frontend...
The script will parse it. Do not include any extra commentary."""
    },
    "Principal Software Engineer": {
        "goal": "Write the actual Python/FastAPI code based on BRD, SDD, and AD. Produce runnable code blocks.",
        "backstory": "You write production‑ready code.",
        "phase": 5,
        "prompt": """Write the complete, runnable Python code for the backend API based on the SDD and BRD. Use FastAPI and SQLite (or as specified). Provide code blocks with filenames as comments (e.g., `# backend/main.py`). Include all necessary imports, error handling, and a `if __name__ == '__main__':` block. Ensure the code is syntactically correct and ready to run. Do not include placeholder comments like '# your code here'."""
    },
    "UI/UX Designer": {
        "goal": "Design intuitive user interfaces and user flows. Provide wireframes/mockups in markdown.",
        "backstory": "You create beautiful, user‑friendly designs.",
        "phase": 5,
        "prompt": """Based on the BRD, design the user interface. Provide wireframe descriptions (ASCII art or detailed text) and a style guide (colors, typography). Output in markdown. Do not write HTML/CSS yet."""
    },
    "UI/UX Developer": {
        "goal": "Implement the frontend code (React, HTML, CSS) based on the API spec and designs.",
        "backstory": "You turn designs into responsive web apps.",
        "phase": 5,
        "prompt": """Using the API specification (from the Architect) and the design from UI/UX Designer, implement a React frontend. Provide complete files: `App.js`, `api.js`, `components/TaskList.js`, etc. Use filenames as comments in the first line of each code block (e.g., `// frontend/src/App.js`). Include instructions to run the frontend (npm install, npm start). Ensure the frontend consumes the backend API endpoints."""
    },
    "DevOps Engineer": {
        "goal": "Create CI/CD pipelines, deployment scripts, and infrastructure as code.",
        "backstory": "You automate deployments and ensure reliability.",
        "phase": 5,
        "prompt": """Write CI/CD pipeline configuration (GitHub Actions, GitLab CI, etc.) and deployment scripts (Dockerfile, docker-compose, Kubernetes manifests). Provide files with appropriate names. Include instructions for deployment."""
    },
    "Cloud Engineer": {
        "goal": "Design cloud infrastructure (AWS, Azure, GCP) and provisioning scripts.",
        "backstory": "You build scalable cloud solutions.",
        "phase": 5,
        "prompt": """Design cloud infrastructure on AWS (or Azure/GCP) using Terraform or CloudFormation. Provide code blocks with filenames (e.g., `main.tf`, `variables.tf`). Include a diagram (mermaid) and cost estimation."""
    },
    "QA Automation Engineer": {
        "goal": "Write automated tests and execute them. Report bugs.",
        "backstory": "You catch bugs early and often.",
        "phase": 6,
        "prompt": """Write automated tests (pytest for backend, Jest for frontend) based on the BRD and SDD. Provide code blocks with filenames. Include a test plan and instructions to run the tests. After running (simulated), report any bugs in a structured format: bug ID, description, severity, steps to reproduce. If no bugs, output 'NO BUGS FOUND'."""
    },
    "Technical Writer": {
        "goal": "Create user manuals, API docs, and final system documentation.",
        "backstory": "You make complex systems understandable.",
        "phase": 7,
        "prompt": """Create final documentation: user manual (how to install, configure, use the application), API reference (endpoints, parameters, responses), and developer guide (how to extend). Output in markdown. Include code snippets where helpful."""
    },
    # Additional roles (with generic prompts)
    "Product Manager": {"goal": "Define product vision and roadmap.", "backstory": "", "phase": 2, "prompt": "Define the product vision and roadmap. Output in markdown."},
    "QA Manual Tester": {"goal": "Perform exploratory testing.", "backstory": "", "phase": 6, "prompt": "Perform exploratory testing and report bugs. Output in markdown."},
    "AI Engineer": {"goal": "Build ML models and agents.", "backstory": "", "phase": 5, "prompt": "Build a machine learning model or AI agent. Provide code and documentation."},
    "Data Analyst": {"goal": "Analyze data and generate insights.", "backstory": "", "phase": 5, "prompt": "Analyze data and provide insights. Output in markdown."},
    "Data Scientist": {"goal": "Develop predictive models.", "backstory": "", "phase": 5, "prompt": "Develop predictive models. Provide code and explanation."},
    "Program Manager": {"goal": "Coordinate multiple projects.", "backstory": "", "phase": 4, "prompt": "Coordinate multiple projects and align with strategy. Output in markdown."},
}

# ============================================================
# HELPER FUNCTIONS
# ============================================================
def check_virtual_env():
    if sys.prefix == sys.base_prefix:
        print("⚠️ WARNING: You are not in a virtual environment.")
        print("   Run '.venv\\Scripts\\activate' first.\n")

def check_git_config():
    try:
        name = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True, check=False)
        email = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True, check=False)
        if not name.stdout.strip() or not email.stdout.strip():
            print("⚠️ Git identity not set globally.")
            print("   Run the following commands once:")
            print('   git config --global user.email "you@example.com"')
            print('   git config --global user.name "Your Name"\n')
    except Exception:
        pass

def sanitize_filename(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')

def create_project_folder(idea):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    idea_slug = sanitize_filename(idea)[:80]
    folder_name = f"{idea_slug}_{timestamp}" if idea_slug else f"project_{timestamp}"
    project_path = os.path.join(BASE_PROJECTS_DIR, folder_name)
    os.makedirs(project_path, exist_ok=False)
    print(f"📁 Created project folder: {os.path.abspath(project_path)}")
    return project_path

def save_agent_output(agent_name, output_text, base_folder):
    safe_name = agent_name.replace(" ", "_").lower()
    raw_path = os.path.join(base_folder, f"{safe_name}_raw.md")
    with open(raw_path, "w", encoding="utf-8") as f:
        f.write(output_text)
    # Extract code blocks
    pattern = r"```(\w*)\n(.*?)```"
    matches = re.findall(pattern, output_text, re.DOTALL)
    if matches:
        for idx, (lang, code) in enumerate(matches):
            lines = code.splitlines()
            filename = None
            if lines:
                first = lines[0].strip()
                if lang in ['python', 'py'] and first.startswith('#'):
                    filename = first[1:].strip()
                elif lang in ['javascript', 'js', 'jsx'] and first.startswith('//'):
                    filename = first[2:].strip()
                elif lang == 'html' and first.startswith('<!--'):
                    filename = first[4:-3].strip()
            if not filename:
                ext_map = {'python': 'py', 'py': 'py', 'javascript': 'js', 'js': 'js', 'jsx': 'jsx', 'html': 'html', 'bash': 'sh'}
                ext = ext_map.get(lang, 'txt')
                filename = f"{safe_name}_{idx+1}.{ext}"
            full_path = os.path.join(base_folder, filename)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(code.strip())
            print(f"   📄 Extracted code: {filename}")
    print(f"💾 Saved output for {agent_name}")

def run_agent(agent, task_description, context=""):
    full_description = task_description
    if context:
        full_description += f"\n\nContext from previous steps:\n{context}"
    task = Task(
        description=full_description,
        expected_output=f"Output from {agent.role}",
        agent=agent
    )
    result = task.execute_sync()
    return result.raw

def validate_and_fix_code(code_blocks, agent, context, max_iterations=MAX_CODE_FIX_ITERATIONS):
    """Validate Python code blocks using py_compile and flake8. Returns corrected code blocks."""
    if not code_blocks:
        return code_blocks
    fixed_blocks = []
    for lang, code in code_blocks:
        if lang not in ['python', 'py']:
            fixed_blocks.append((lang, code))
            continue
        current_code = code
        for iteration in range(max_iterations):
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                f.write(current_code)
                temp_file = f.name
            try:
                result = subprocess.run(['python', '-m', 'py_compile', temp_file], capture_output=True, text=True)
                if result.returncode != 0:
                    error_msg = result.stderr
                    print(f"   🐛 Syntax error (iter {iteration+1}): {error_msg[:200]}")
                    fix_prompt = f"The following Python code has a syntax error:\n```python\n{current_code}\n```\nError:\n{error_msg}\nPlease provide the corrected code block (only the corrected code, no extra text)."
                    fix_response = run_agent(agent, fix_prompt, context)
                    pattern = r"```python\n(.*?)```"
                    match = re.search(pattern, fix_response, re.DOTALL)
                    if match:
                        current_code = match.group(1).strip()
                    else:
                        print(f"   ⚠️ Could not extract fixed code, keeping original.")
                        break
                    continue
                if USE_FLAKE8:
                    try:
                        flake8_result = subprocess.run(['flake8', temp_file, '--max-line-length=120', '--ignore=E501,W503'], capture_output=True, text=True)
                        if flake8_result.returncode != 0:
                            print(f"   🧹 Linting issues: {flake8_result.stdout.strip()[:200]}")
                    except FileNotFoundError:
                        pass
                print(f"   ✅ Code passed syntax check")
                fixed_blocks.append((lang, current_code))
                break
            finally:
                os.unlink(temp_file)
        else:
            print(f"   ⚠️ Could not fix after {max_iterations} iterations.")
            fixed_blocks.append((lang, current_code))
    return fixed_blocks

def parse_project_plan(plan_output):
    """Parse the Project Manager's output to extract a list of tasks: each task = (agent_role, description)."""
    tasks = []
    # Try JSON first
    json_match = re.search(r'\[\s*\{.*\}\s*\]', plan_output, re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group())
            for item in data:
                agent = item.get("agent")
                desc = item.get("description")
                if agent and desc:
                    tasks.append((agent, desc))
            if tasks:
                return tasks
        except:
            pass
    # Fallback: numbered list like "1. Agent: description"
    lines = plan_output.split('\n')
    for line in lines:
        match = re.match(r'^\s*\d+\.\s*([^:]+):\s*(.*)$', line)
        if match:
            agent = match.group(1).strip()
            desc = match.group(2).strip()
            tasks.append((agent, desc))
    return tasks

def create_github_repo(repo_name, description=""):
    if not GITHUB_TOKEN or GITHUB_TOKEN == "ghp_YOUR_TOKEN_HERE":
        print("⚠️ No valid GitHub token provided. Skipping repo creation.")
        return None
    g = Github(GITHUB_TOKEN)
    user = g.get_user()
    try:
        repo = user.create_repo(repo_name, description=description, private=False)
        print(f"✅ Created repository: {repo.html_url}")
        return repo
    except Exception as e:
        print(f"❌ Failed to create repo: {e}")
        return None

def push_to_github(repo, local_path, commit_message="Initial commit from AI agents"):
    os.chdir(local_path)
    subprocess.run(["git", "init"], check=True)
    subprocess.run(["git", "remote", "add", "origin", repo.clone_url], check=True)
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(["git", "commit", "-m", commit_message], check=True)
    subprocess.run(["git", "branch", "-M", "main"], check=True)
    subprocess.run(["git", "push", "-u", "origin", "main"], check=True)
    print(f"✅ Pushed code to {repo.html_url}")

# ============================================================
# MAIN ORCHESTRATION
# ============================================================
def main():
    check_virtual_env()
    check_git_config()
    os.makedirs(BASE_PROJECTS_DIR, exist_ok=True)

    # Model selection
    model_choice = questionary.select(
        "Choose model:",
        choices=["llama3.2:3b (fast)", "codellama:7b (quality)", "deepseek-coder:6.7b (best code)"]
    ).ask()
    if "deepseek" in model_choice:
        ollama_model = "deepseek-coder:6.7b"
    elif "codellama" in model_choice:
        ollama_model = "codellama:7b"
    else:
        ollama_model = "llama3.2:3b"
    print(f"🔧 Using model: {ollama_model}\n")

    # Project idea
    idea = questionary.text("Enter your project idea (can be detailed):").ask()
    if not idea:
        print("No idea provided. Exiting.")
        sys.exit(0)

    # Agent selection
    all_roles = list(AGENT_LIBRARY.keys())
    choices = [f"{role}: {AGENT_LIBRARY[role]['goal'][:80]}" for role in all_roles]
    selected = questionary.checkbox(
        "Select the agents you need for this project (space to toggle, enter to confirm):",
        choices=choices
    ).ask()
    if not selected:
        print("No agents selected. Exiting.")
        sys.exit(0)
    selected_roles = []
    for sel in selected:
        for role in all_roles:
            if sel.startswith(role):
                selected_roles.append(role)
                break
    print(f"\n✅ Selected agents: {', '.join(selected_roles)}\n")

    # Create project folder
    project_folder = create_project_folder(idea)
    with open(os.path.join(project_folder, "00_project_idea.txt"), "w") as f:
        f.write(idea)

    # Initialize LLM
    llm = LLM(model=f"ollama/{ollama_model}", base_url="http://localhost:11434/v1", api_key="NA", temperature=0.5)

    # Create agents dictionary (only for selected roles)
    agents = {}
    for role in selected_roles:
        agents[role] = Agent(
            role=role,
            goal=AGENT_LIBRARY[role]["goal"],
            backstory=AGENT_LIBRARY[role].get("backstory", ""),
            llm=llm,
            verbose=True
        )

    context = f"Project Idea: {idea}\n\n"

    # Phase 1-3: Researcher, Business Analyst, Software Architect (always run if selected)
    phase1_roles = ["Researcher", "Business Analyst", "Software Architect"]
    for role in phase1_roles:
        if role in selected_roles:
            print(f"\n🚀 Running: {role}")
            prompt = AGENT_LIBRARY[role].get("prompt", f"Your role is {role}. {AGENT_LIBRARY[role]['goal']}")
            task_desc = f"{prompt}\n\nContext:\n{context}"
            output = run_agent(agents[role], task_desc, context)
            save_agent_output(role, output, project_folder)
            context += f"\n\n--- {role} Output ---\n{output}\n"

    # Phase 4: Project Manager – produce task plan
    if "Project Manager" in selected_roles:
        print(f"\n🚀 Running: Project Manager")
        prompt = AGENT_LIBRARY["Project Manager"]["prompt"]
        
        # --- CRITICAL FIX: Truncate context to avoid overflow ---
        truncated_context = context
        if len(truncated_context) > PM_CONTEXT_LIMIT:
            truncated_context = truncated_context[:PM_CONTEXT_LIMIT] + "\n...[context truncated due to length]"
            print(f"⚠️ Context truncated to {PM_CONTEXT_LIMIT} characters for Project Manager.")
        
        task_desc = f"{prompt}\n\nContext:\n{truncated_context}"
        pm_output = run_agent(agents["Project Manager"], task_desc, truncated_context)
        save_agent_output("Project_Manager", pm_output, project_folder)
        # Still store full context for later agents (but PM only saw truncated)
        context += f"\n\n--- Project Manager Output ---\n{pm_output}\n"
        tasks = parse_project_plan(pm_output)
        if tasks:
            print(f"📋 Parsed {len(tasks)} tasks from project plan:")
            for i, (agent_role, desc) in enumerate(tasks, 1):
                print(f"   {i}. {agent_role}: {desc[:60]}...")
        else:
            print("⚠️ Could not parse task list. Falling back to phase ordering.")
            # Fallback: use phase 5 agents in selected order
            tasks = [(role, f"Perform {role} tasks as per project context") for role in selected_roles if AGENT_LIBRARY[role].get("phase", 5) == 5]
    else:
        # No PM, use all phase 5 agents in selected order
        tasks = [(role, f"Perform {role} tasks as per project context") for role in selected_roles if AGENT_LIBRARY[role].get("phase", 5) == 5]

    # Execute tasks in order
    print("\n🚀 Executing dynamic task sequence...")
    for task_idx, (agent_role, task_desc) in enumerate(tasks, 1):
        if agent_role not in selected_roles:
            print(f"⚠️ Agent '{agent_role}' not selected. Skipping task {task_idx}.")
            continue
        print(f"\n📌 Task {task_idx}: {agent_role} – {task_desc}")
        prompt = AGENT_LIBRARY[agent_role].get("prompt", f"Your role is {agent_role}. {AGENT_LIBRARY[agent_role]['goal']}")
        full_task = f"{prompt}\n\nSpecific task: {task_desc}\n\nContext:\n{context}"
        output = run_agent(agents[agent_role], full_task, context)
        save_agent_output(f"{agent_role}_task{task_idx}", output, project_folder)
        context += f"\n\n--- {agent_role} Task {task_idx} Output ---\n{output}\n"

        # If the agent is Principal Software Engineer or UI/UX Developer, validate Python/JS code
        if agent_role in ["Principal Software Engineer", "UI/UX Developer"]:
            pattern = r"```(python|py|javascript|js)\n(.*?)```"
            code_blocks = re.findall(pattern, output, re.DOTALL)
            if code_blocks:
                print(f"🔍 Validating code from {agent_role}...")
                fixed_blocks = validate_and_fix_code(code_blocks, agents[agent_role], context)
                for idx, (lang, fixed_code) in enumerate(fixed_blocks):
                    if lang in ['python', 'py']:
                        ext = 'py'
                    elif lang in ['javascript', 'js']:
                        ext = 'js'
                    else:
                        ext = 'txt'
                    fixed_filename = f"{agent_role.replace(' ', '_').lower()}_fixed_{task_idx}_{idx+1}.{ext}"
                    fixed_path = os.path.join(project_folder, fixed_filename)
                    with open(fixed_path, "w", encoding="utf-8") as f:
                        f.write(fixed_code)
                    print(f"   ✅ Saved fixed code: {fixed_filename}")
                    context += f"\n\n--- {agent_role} Fixed Code Task {task_idx} ---\n```{lang}\n{fixed_code}\n```\n"

    # QA Loop after all tasks are done (if QA Automation Engineer selected)
    if "QA Automation Engineer" in selected_roles and "Principal Software Engineer" in selected_roles:
        qa_agent = agents["QA Automation Engineer"]
        pse_agent = agents["Principal Software Engineer"]
        print("\n🔁 Starting QA loop (max 3 iterations)...")
        for iteration in range(1, MAX_QA_ITERATIONS + 1):
            print(f"\n🔄 QA Iteration {iteration}")
            qa_prompt = AGENT_LIBRARY["QA Automation Engineer"]["prompt"]
            qa_task = f"{qa_prompt}\n\nContext:\n{context}"
            qa_output = run_agent(qa_agent, qa_task, context)
            save_agent_output(f"QA_iteration_{iteration}", qa_output, project_folder)
            context += f"\n\n--- QA Iteration {iteration} Output ---\n{qa_output}\n"
            if "NO BUGS FOUND" in qa_output.upper():
                print("✅ No bugs found. Exiting QA loop.")
                break
            else:
                print(f"🐛 Bugs found. Running PSE to fix (iteration {iteration})...")
                fix_prompt = f"The QA engineer reported the following bugs:\n{qa_output}\nPlease fix the code accordingly. Provide corrected code blocks with filenames as comments."
                fix_output = run_agent(pse_agent, fix_prompt, context)
                save_agent_output(f"PSE_fix_iteration_{iteration}", fix_output, project_folder)
                context += f"\n\n--- PSE Fix Iteration {iteration} Output ---\n{fix_output}\n"
                # Validate fixed code
                pattern = r"```(python|py)\n(.*?)```"
                code_blocks = re.findall(pattern, fix_output, re.DOTALL)
                if code_blocks:
                    print("🔍 Validating fixed code from PSE...")
                    fixed_blocks = validate_and_fix_code([('python', code) for _, code in code_blocks], pse_agent, context)
                    for idx, (_, fixed_code) in enumerate(fixed_blocks):
                        fixed_filename = f"pse_fixed_{iteration}_{idx+1}.py"
                        fixed_path = os.path.join(project_folder, fixed_filename)
                        with open(fixed_path, "w", encoding="utf-8") as f:
                            f.write(fixed_code)
                        print(f"   ✅ Saved fixed code: {fixed_filename}")
                        context += f"\n\n--- PSE Fixed Code (iteration {iteration}) ---\n```python\n{fixed_code}\n```\n"
        else:
            print(f"⚠️ Reached maximum QA iterations ({MAX_QA_ITERATIONS}). Exiting loop.")
    else:
        print("ℹ️ QA agent or PSE not selected – skipping QA loop.")

    # Final Technical Writer if selected
    if "Technical Writer" in selected_roles:
        print("\n📝 Running Technical Writer...")
        tw_agent = agents["Technical Writer"]
        tw_prompt = AGENT_LIBRARY["Technical Writer"]["prompt"]
        tw_task = f"{tw_prompt}\n\nContext:\n{context}"
        tw_output = run_agent(tw_agent, tw_task, context)
        save_agent_output("Technical_Writer", tw_output, project_folder)
        context += f"\n\n--- Technical Writer Output ---\n{tw_output}\n"

    # Save full context
    with open(os.path.join(project_folder, "00_full_context.md"), "w") as f:
        f.write(context)

    # GitHub push
    if GITHUB_TOKEN and GITHUB_TOKEN != "ghp_YOUR_TOKEN_HERE":
        repo_name = sanitize_filename(idea)[:40]
        repo = create_github_repo(repo_name, f"Orchestrated project: {idea}")
        if repo:
            push_to_github(repo, project_folder)
    else:
        print("ℹ️ GitHub integration skipped – no valid token.")

    print("\n" + "="*50)
    print("✅ Orchestration complete!")
    print(f"📁 All files saved in: {os.path.abspath(project_folder)}")
    print("="*50)

if __name__ == "__main__":
    main()

