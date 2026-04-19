import os
from crewai import Agent, Task, LLM

os.environ["OPENAI_API_KEY"] = "NA"
os.environ["OPENAI_API_BASE"] = "http://localhost:11434/v1"

llm = LLM(model="ollama/deepseek-coder:6.7b", base_url="http://localhost:11434/v1", api_key="NA", temperature=0.5)

pm_agent = Agent(
    role="Project Manager",
    goal="Create a project plan",
    backstory="",
    llm=llm,
    verbose=True
)

prompt = """Create a simple project plan for a "Hello World" web app. Output a JSON array like:
[
  {"agent": "Principal Software Engineer", "description": "Create backend"},
  {"agent": "UI/UX Developer", "description": "Create frontend"}
]
Only output the JSON, no extra text."""

task = Task(description=prompt, expected_output="JSON array", agent=pm_agent)
result = task.execute_sync()
print("=== OUTPUT ===")
print(result)