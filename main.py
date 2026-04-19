import os
import subprocess
import shutil
import sys
import re
from crewai import Agent, Task, Crew, Process, LLM
from github import Github

# ============================================================
# CONFIGURATION
# ============================================================
GITHUB_TOKEN = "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"   # <-- REPLACE with your token
OLLAMA_MODEL = "codellama:7b"
OLLAMA_BASE_URL = "http://localhost:11434/v1"
PROJECT_FOLDER = "generated_project"

# ============================================================
# HELPER FUNCTIONS
# ============================================================
def check_virtual_env():
    import sys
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

def force_rmtree(path):
    if not os.path.exists(path):
        return
    for root, dirs, files in os.walk(path):
        for file in files:
            file_path = os.path.join(root, file)
            try:
                os.chmod(file_path, 0o600)
            except Exception:
                pass
    shutil.rmtree(path, ignore_errors=True)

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
# CREW SETUP (three fixed agents)
# ============================================================
def main():
    check_virtual_env()
    check_git_config()
    
    force_rmtree(PROJECT_FOLDER)
    os.makedirs(PROJECT_FOLDER, exist_ok=True)
    
    idea = input("Enter your project idea: ")
    
    llm = LLM(model=f"ollama/{OLLAMA_MODEL}", base_url=OLLAMA_BASE_URL, api_key="NA")
    
    pm = Agent(role="Project Manager", goal="Break down the project idea into technical requirements", backstory="Experienced PM", llm=llm, verbose=True)
    dev = Agent(role="Lead Developer", goal="Generate full code for the project", backstory="Senior full-stack developer", llm=llm, verbose=True)
    qa = Agent(role="QA Engineer", goal="Write tests to ensure code quality", backstory="Meticulous tester", llm=llm, verbose=True)
    
    task_spec = Task(description=f"Project idea: {idea}. Write a detailed technical spec.", expected_output="Markdown spec", agent=pm)
    task_code = Task(description="Based on spec, generate full code. Include React, FastAPI, requirements.txt.", expected_output="Code files", agent=dev)
    task_tests = Task(description="Write unit tests for the backend and frontend.", expected_output="Pytest files", agent=qa)
    
    crew = Crew(agents=[pm, dev, qa], tasks=[task_spec, task_code, task_tests], process=Process.sequential, verbose=True)
    crew.kickoff(inputs={"idea": idea})
    
    print("\n💾 Saving outputs...")
    save_files_from_task_output(str(task_spec.output), "spec", PROJECT_FOLDER)
    save_files_from_task_output(str(task_code.output), "code", PROJECT_FOLDER)
    save_files_from_task_output(str(task_tests.output), "tests", PROJECT_FOLDER)
    
    if GITHUB_TOKEN and GITHUB_TOKEN != "ghp_YOUR_TOKEN_HERE":
        repo_name = idea.replace(" ", "-").lower()[:50]
        repo = create_github_repo(repo_name, f"AI generated project: {idea}")
        if repo:
            push_to_github(repo, PROJECT_FOLDER)
    else:
        print("ℹ️ GitHub integration skipped.")
    
    print(f"\n✅ Complete! Files in {os.path.abspath(PROJECT_FOLDER)}")

if __name__ == "__main__":
    main()