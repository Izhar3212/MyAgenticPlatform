import os
import logging
import structlog
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from crewai import Agent, Task, LLM
import uvicorn

# ============================================================
# FORCE LOCAL OLLAMA – MUST BE AT THE VERY TOP
# ============================================================
os.environ["OPENAI_API_KEY"] = "ollama"
os.environ["OPENAI_BASE_URL"] = "http://localhost:11434/v1"   # Correct key
os.environ["OLLAMA_KEEP_ALIVE"] = "-1"
os.environ.pop("OPENAI_API_TYPE", None)   # Remove conflicting setting

# ============================================================
# STRUCTURED LOGGING
# ============================================================
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ]
)
logger = structlog.get_logger()

app = FastAPI(title="Agent Service")

class RunRequest(BaseModel):
    context: str
    instruction: str | None = None
    model: str | None = None

class RunResponse(BaseModel):
    output: str


# ============================================================
# AGENT CREATION – FIXED FOR OLLAMA
# ============================================================
def create_agent(role: str, goal: str, backstory: str, model: str = "deepseek-coder:6.7b", temperature: float = 0.3):
    # Defensive environment setup
    os.environ["OPENAI_API_KEY"] = "ollama"
    os.environ["OPENAI_BASE_URL"] = "http://localhost:11434/v1"
    os.environ["OLLAMA_KEEP_ALIVE"] = "-1"

    # Use correct CrewAI LLM with ollama/ prefix
    llm = LLM(
        model=f"ollama/{model}",           # This prefix is critical for local Ollama
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        temperature=temperature,
        max_tokens=8192,
        timeout=600,
    )

    print(f"DEBUG: Created agent '{role}' with model=ollama/{model}")

    return Agent(
        role=role,
        goal=goal,
        backstory=backstory,
        llm=llm,
        verbose=False,
        allow_delegation=False,
        memory=False,           # <<< VERY IMPORTANT for local models
        max_iter=1,
    )


# ============================================================
# SERVICE STARTER
# ============================================================
def start_service(role: str, goal: str, backstory: str, default_prompt: str, port: int, 
                  model: str = "deepseek-coder:6.7b", temperature: float = 0.3):
    
    # Create initial agent
    agent = create_agent(role, goal, backstory, model, temperature)

    @app.get("/health")
    async def health():
        return {
            "status": "ok", 
            "agent": role, 
            "model": model, 
            "port": port
        }

    @app.post("/run", response_model=RunResponse)
    async def run_agent(request: RunRequest):
        try:
            active_model = request.model or model
            
            # Re-create agent if different model is requested
            if active_model != model:
                nonlocal agent
                agent = create_agent(role, goal, backstory, active_model, temperature)

            # Build full prompt
            full_prompt = f"{default_prompt}\n\nCONTEXT:\n{request.context}"
            if request.instruction:
                full_prompt += f"\n\nSPECIFIC INSTRUCTION / TASK:\n{request.instruction}"
            
            full_prompt += "\n\nRespond ONLY with the requested output. Do not add explanations outside the required format."

            logger.info("agent_run_started", 
                        agent=role, 
                        model=active_model, 
                        context_length=len(request.context))

            task = Task(
                description=full_prompt, 
                expected_output=f"Output from {role}", 
                agent=agent
            )
            
            result = task.execute_sync()
            
            logger.info("agent_run_completed", 
                        agent=role, 
                        output_length=len(result.raw))
            
            return RunResponse(output=result.raw)

        except Exception as e:
            logger.error("agent_run_failed", 
                         agent=role, 
                         error=str(e), 
                         exc_info=True)
            raise HTTPException(status_code=500, detail=str(e))

    print(f"🚀 Starting {role} service on port {port} (model: {model}, temp: {temperature})")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    # This file is meant to be imported by individual service files
    print("This is a base service file. Import and call start_service() from your specific service files.")
    pass