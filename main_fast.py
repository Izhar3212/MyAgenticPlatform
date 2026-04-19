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
# FORCE OLLAMA – prevent any OpenAI calls
# ============================================================
os.environ["OPENAI_API_KEY"] = "NA"
os.environ["OPENAI_API_BASE"] = "http://localhost:11434/v1"

# ============================================================
# CONFIGURATION
# ============================================================
GITHUB_TOKEN = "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"   # <-- REPLACE with your token
OLLAMA_MODEL = "llama3.2:3b"           # fast model
OLLAMA_BASE_URL = "http://localhost:11434/v1"
BASE_PROJECTS_DIR = "generated_projects_fast"

# Only 3 agents for a reliable, fast run
FAST_AGENTS = ["Software Architect", "Principal Software Engineer", "Technical Writer"]

AGENT_LIBRARY = {
    "Software Architect": {
        "goal": "Design the high-level structure of the software system, choosing appropriate technologies and patterns.",
        "backstory": "You ensure scalability, security, and maintainability."
    },
    "Principal Software Engineer": {
        "goal": "Write the actual Python/FastAPI code for the core features. Produce runnable code blocks with filenames as comments (e.g., '# backend/main.py'). Do not give generic advice.",
        "backstory": "You are a hands-on expert who writes production‑ready code."
    },
    "Technical Writer": {
        "goal": "Document the code, APIs, and user guides clearly and concisely. Include markdown with code examples.",
        "backstory": "You make complex technical concepts easy to understand."
    }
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
# MAIN EXECUTION
# ============================================================
if __name__ == "__main__":
    check_virtual_env()
    check_git_config()
    
    os.makedirs(BASE_PROJECTS_DIR, exist_ok=True)
    
    print("\n🔧 Enter a SHORT project idea (max 150 characters):")
    idea = questionary.text("Project idea:").ask()
    if not idea or len(idea) > 150:
        print("❌ Idea too long or empty. Please keep it under 150 characters.")
        sys.exit(0)
    
    project_folder = create_project_folder(idea)
    selected_roles = FAST_AGENTS
    print(f"\n✅ Selected agents: {', '.join(selected_roles)}\n")
    
    llm = LLM(model=f"ollama/{OLLAMA_MODEL}", base_url=OLLAMA_BASE_URL, api_key="NA", temperature=0.5)
    agents = []
    tasks = []
    for role in selected_roles:
        agent = Agent(role=role, goal=AGENT_LIBRARY[role]["goal"], backstory=AGENT_LIBRARY[role]["backstory"], llm=llm, verbose=True)
        agents.append(agent)
        task_desc = f"Project idea: '{idea}'. Your role: {role}. {AGENT_LIBRARY[role]['goal']} Provide output in markdown. Keep concise (max 800 words). Include code blocks if relevant."
        tasks.append(Task(description=task_desc, expected_output=f"Output from {role}", agent=agent))
    
    crew = Crew(agents=agents, tasks=tasks, process=Process.sequential, verbose=True)
    print("🚀 Running crew...\n")
    crew.kickoff(inputs={"idea": idea})
    
    print("\n💾 Saving outputs...")
    for i, task in enumerate(tasks):
        if task.output:
            role_name = selected_roles[i].replace(" ", "_").lower()
            save_files_from_task_output(str(task.output), role_name, project_folder)
        else:
            print(f"⚠️ No output from {selected_roles[i]}")
    
    if GITHUB_TOKEN and GITHUB_TOKEN != "ghp_YOUR_TOKEN_HERE":
        repo_name = sanitize_filename(idea)[:40]
        repo = create_github_repo(repo_name, f"AI generated: {idea}")
        if repo:
            push_to_github(repo, project_folder)
    else:
        print("ℹ️ GitHub integration skipped.")
    
    print("\n✅ Done!")
    print(f"📁 Files saved in: {os.path.abspath(project_folder)}")