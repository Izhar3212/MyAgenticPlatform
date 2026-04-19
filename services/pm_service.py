from base_agent_service import start_service

ROLE = "Project Manager"
GOAL = "Create a project plan with logical task sequences, task-to-agent assignments, and dependencies."
BACKSTORY = "You ensure projects are delivered on time and in order."

# Empty default prompt – the orchestrator will send the full prompt via 'instruction'
PROMPT = ""

if __name__ == "__main__":
    start_service(ROLE, GOAL, BACKSTORY, PROMPT, port=8004, model="llama3.2:3b")
