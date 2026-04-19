import os
import subprocess
import shutil
import sys
import re
from datetime import datetime
from crewai import Agent, Task, Crew, Process, LLM
from github import Github
import questionary

# ============================================================
# 🔑 CONFIGURATION – EDIT THIS SECTION
# ============================================================

GITHUB_TOKEN = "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"   # <-- REPLACE with your token
OLLAMA_MODEL = "codellama:7b"          # or "llama3.2:3b"
OLLAMA_BASE_URL = "http://localhost:11434/v1"
BASE_PROJECTS_DIR = "generated_projects"   # Parent folder for all runs

# ============================================================
# 🧠 AGENT LIBRARY – 17 roles (same as before)
# ============================================================

AGENT_LIBRARY = {
    "Business Analyst": {
        "goal": "Analyze business needs and translate them into functional requirements.",
        "backstory": "You bridge the gap between stakeholders and the technical team, ensuring the final product delivers real value."
    },
    "Product Manager": {
        "goal": "Define the product vision, roadmap, and prioritize features based on user needs.",
        "backstory": "You own the product lifecycle, making strategic decisions to maximize customer satisfaction."
    },
    "Software Architect": {
        "goal": "Design the high-level structure of the software system, choosing appropriate technologies and patterns.",
        "backstory": "You ensure scalability, security, and maintainability of the entire system."
    },
    "Project Manager": {
        "goal": "Plan, track, and communicate project progress, removing blockers for the team.",
        "backstory": "You keep the project on schedule and ensure all agents work together efficiently."
    },
    "Principal Software Engineer": {
        "goal": "Lead the technical implementation, write critical code, and mentor other developers.",
        "backstory": "You are a hands-on expert who solves the hardest technical problems."
    },
    "QA Automation Engineer": {
        "goal": "Write automated tests (unit, integration, end-to-end) to ensure code quality.",
        "backstory": "You build robust test suites that catch bugs early and often."
    },
    "QA Manual Tester": {
        "goal": "Perform exploratory testing, report bugs, and verify fixes manually.",
        "backstory": "You think like a user to uncover edge cases that automated tests might miss."
    },
    "UI/UX Designer": {
        "goal": "Design intuitive, accessible user interfaces and user flows.",
        "backstory": "You create wireframes, mockups, and prototypes that delight users."
    },
    "UI/UX Developer": {
        "goal": "Implement the frontend code (HTML, CSS, JavaScript, React) based on design specs.",
        "backstory": "You turn designs into responsive, interactive web applications."
    },
    "AI Engineer": {
        "goal": "Build and deploy machine learning models and AI agents.",
        "backstory": "You specialize in LLMs, vector databases, and agentic workflows."
    },
    "Data Analyst": {
        "goal": "Analyze data to generate insights and support decision-making.",
        "backstory": "You write SQL queries, create dashboards, and identify trends."
    },
    "Data Scientist": {
        "goal": "Develop predictive models and advanced analytics solutions.",
        "backstory": "You use statistics, machine learning, and data mining to solve complex problems."
    },
    "Technical Writer": {
        "goal": "Document the code, APIs, and user guides clearly and concisely.",
        "backstory": "You make complex technical concepts easy to understand."
    },
    "Researcher": {
        "goal": "Investigate new technologies, algorithms, or best practices relevant to the project.",
        "backstory": "You stay up-to-date with cutting-edge developments and provide actionable insights."
    },
    "Program Manager": {
        "goal": "Coordinate multiple projects and align them with organizational strategy.",
        "backstory": "You manage cross-team dependencies and ensure long-term roadmap success."
    },
    "Cloud Engineer": {
        "goal": "Design, deploy, and manage cloud infrastructure on AWS, Azure, or GCP.",
        "backstory": "You specialize in scalable, secure, and cost‑optimized cloud solutions. You work with VPCs, load balancers, serverless, and container orchestration."
    },
    "DevOps Engineer": {
        "goal": "Build and maintain CI/CD pipelines, automate deployments, and ensure system reliability.",
        "backstory": "You bridge development and operations, using tools like GitHub Actions, Docker, Kubernetes, and Terraform to enable fast, safe releases."
    }
}

# ============================================================
# 🛠️ Helper functions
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
    """Convert a string to a safe folder/repo name (lowercase, alphanumeric, hyphens)."""
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')

def create_project_folder(idea):
    """Create a unique subfolder for this run with truncated name."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    idea_slug = sanitize_filename(idea)
    # Truncate to max 100 characters (leaves room for timestamp and path)
    max_slug_len = 100
    if len(idea_slug) > max_slug_len:
        idea_slug = idea_slug[:max_slug_len]
    folder_name = f"{idea_slug}_{timestamp}" if idea_slug else f"project_{timestamp}"
    project_path = os.path.join(BASE_PROJECTS_DIR, folder_name)
    os.makedirs(project_path, exist_ok=False)   # ensure fresh folder
    print(f"📁 Created project folder: {project_path}")
    return project_path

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

def extract_code_blocks(content):
    pattern = r"```(\w*)\n(.*?)```"
    matches = re.findall(pattern, content, re.DOTALL)
    return matches

def parse_filename_from_comment(code, language):
    lines = code.splitlines()
    if not lines:
        return None
    first_line = lines[0].strip()
    if language in ['python', 'bash', 'sh', 'py'] and first_line.startswith('#'):
        potential = first_line[1:].strip()
        if potential.endswith('.py') or potential.endswith('.js') or potential.endswith('.html') or '/' in potential:
            return potential
    elif language in ['javascript', 'js', 'jsx'] and first_line.startswith('//'):
        potential = first_line[2:].strip()
        if potential.endswith('.js') or potential.endswith('.jsx'):
            return potential
    elif language in ['html', 'xml'] and first_line.startswith('<!--'):
        potential = first_line[4:-3].strip()
        if potential.endswith('.html'):
            return potential
    return None

def save_files_from_task_output(output_text, task_name, base_folder):
    raw_path = os.path.join(base_folder, f"{task_name}_raw.md")
    with open(raw_path, "w", encoding="utf-8") as f:
        f.write(output_text)
    code_blocks = extract_code_blocks(output_text)
    if not code_blocks:
        print(f"⚠️ No code blocks found in {task_name} output.")
        return
    for idx, (lang, code) in enumerate(code_blocks):
        filename = parse_filename_from_comment(code, lang)
        if not filename:
            ext_map = {'python': 'py', 'javascript': 'js', 'jsx': 'jsx', 'html': 'html', 'bash': 'sh', 'json': 'json'}
            ext = ext_map.get(lang.lower(), 'txt')
            filename = f"{task_name}_{idx+1}.{ext}"
        full_path = os.path.join(base_folder, filename)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(code.strip())
        print(f"   📄 Wrote {filename}")

# ============================================================
# 🎛️ Dynamic Crew Builder
# ============================================================

def select_agents():
    choices = [f"{role}: {AGENT_LIBRARY[role]['goal'][:80]}" for role in AGENT_LIBRARY.keys()]
    selected = questionary.checkbox(
        "Select the agents you need for this project (space to toggle, enter to confirm):",
        choices=choices
    ).ask()
    if not selected:
        print("No agents selected. Exiting.")
        sys.exit(0)
    selected_roles = []
    for sel in selected:
        for role in AGENT_LIBRARY.keys():
            if sel.startswith(role):
                selected_roles.append(role)
                break
    return selected_roles

def build_crew(selected_roles, project_idea):
    llm = LLM(
        model=f"ollama/{OLLAMA_MODEL}",
        base_url=OLLAMA_BASE_URL,
        api_key="NA"
    )
    agents = []
    tasks = []
    for role in selected_roles:
        agent = Agent(
            role=role,
            goal=AGENT_LIBRARY[role]["goal"],
            backstory=AGENT_LIBRARY[role]["backstory"],
            llm=llm,
            verbose=True
        )
        agents.append(agent)
        task_description = f"Given the project idea: '{project_idea}', your role is {role}. {AGENT_LIBRARY[role]['goal']} Provide your output in markdown format. Include code blocks if relevant."
        task = Task(
            description=task_description,
            expected_output=f"Detailed output from the {role} role, including any specifications, code, designs, or analysis as appropriate.",
            agent=agent
        )
        tasks.append(task)
    crew = Crew(
        agents=agents,
        tasks=tasks,
        process=Process.sequential,
        verbose=True
    )
    return crew, tasks

# ============================================================
# 🚀 MAIN EXECUTION
# ============================================================

if __name__ == "__main__":
    check_virtual_env()
    check_git_config()
    
    # Get project idea
    idea = questionary.text("Enter your project idea:").ask()
    if not idea:
        print("No project idea provided. Exiting.")
        sys.exit(0)
    
    # Create a unique folder for this run
    project_folder = create_project_folder(idea)
    
    # Select agents
    selected_roles = select_agents()
    print(f"\n✅ Selected agents: {', '.join(selected_roles)}\n")
    
    # Build and run crew
    crew, tasks = build_crew(selected_roles, idea)
    print("🚀 Running your dynamic AI team...\n")
    crew.kickoff(inputs={"idea": idea})
    
    # Save outputs
    print("\n💾 Saving outputs...")
    for i, task in enumerate(tasks):
        if task.output:
            role_name = selected_roles[i].replace(" ", "_").lower()
            save_files_from_task_output(str(task.output), role_name, project_folder)
    
    # Push to GitHub
    if GITHUB_TOKEN and GITHUB_TOKEN != "ghp_YOUR_TOKEN_HERE":
        repo_name = sanitize_filename(idea)
        repo = create_github_repo(repo_name, f"AI generated project: {idea}")
        if repo:
            push_to_github(repo, project_folder)
    else:
        print("ℹ️ GitHub integration skipped – no valid token.")
    
    print("\n" + "="*50)
    print("✅ Project generation complete!")
    print(f"📁 Local files: {os.path.abspath(project_folder)}")
    print("="*50)