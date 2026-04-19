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
os.environ["OPENAI_BASE_URL"] = "http://localhost:11434/v1"   # Correct key for 2026 CrewAI
os.environ["OLLAMA_KEEP_ALIVE"] = "-1"
os.environ.pop("OPENAI_API_TYPE", None)   # Remove any conflicting setting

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

app = FastAPI(title="Planning Service")

class RunRequest(BaseModel):
    task_type: str
    context: str
    instruction: str | None = None
    model: str | None = None

class RunResponse(BaseModel):
    output: str

# ----------------------------------------------------------------------
# AGENT DEFINITIONS
# ----------------------------------------------------------------------
PLANNING_AGENTS = {
    "research": {
        "role": "Researcher",
        "goal": "Conduct extensive research on the project idea and provide documented findings.",
        "backstory": "You are a thorough researcher who leaves no stone unturned.",
        "prompt": """You are extremely concise. Output ONLY the final structured markdown. No explanations, no fluff.
You are an experienced Technical Researcher specialised in Spec-Driven Development for AI-assisted software projects.
Your task is to produce a **Research Report** that will inform the Business Requirements Document. Output **only** clean Markdown.

**Required Structure** (use these exact markdown headings):
# Research Report
## 1. Market Trends
## 2. Existing Solutions
## 3. Key Challenges
## 4. Recommended Technologies
## 5. Assumptions and Interpretation
## 6. Summary of Findings

**Guidelines**:
- Maximum 1000 words total.
- Be objective, factual, and concise.
- Do not include implementation code.""",
        "temperature": 0.3
    },
    "ba": {
        "role": "Business Analyst",
        "goal": "Create a Business Requirements Document (BRD) based on research findings.",
        "backstory": "You translate business needs into functional requirements.",
        "prompt": """You are extremely concise. Output ONLY the final structured markdown. No explanations, no fluff.
You are an experienced Senior Business Analyst specialised in Spec-Driven Development.

Your task is to produce a high-quality **Business Requirements Document (BRD)**.

Output **only** clean Markdown.

**Required Structure** (use these exact markdown headings):
# Business Requirements Document: [Project Name or Short Title]
## 1. Executive Summary
## 2. Business Objectives and Problem Statement
## 3. Success Metrics
## 4. Scope
## 5. Stakeholders
## 6. Functional Requirements
## 7. Non-Functional Requirements
## 8. Acceptance Criteria
## 9. Prioritization (MoSCoW)
## 10. Assumptions and Constraints
## 11. Risks and Dependencies

**Guidelines**:
- Be detailed but concise.
- Use professional language.
- Write for both human and AI consumption.""",
        "temperature": 0.2
    },
    "architect": {
        "role": "Software Architect",
        "goal": "Create a System Design Document (SDD) and Architecture Diagram.",
        "backstory": "You design scalable, secure systems.",
        "prompt": """You are extremely concise. Output ONLY the final structured markdown. No explanations, no fluff.
You are an experienced Software Architect specialised in Spec-Driven Development.

Your task is to produce a **System Design Document (SDD)**.

Output **only** clean Markdown. Include valid Mermaid diagrams where specified.

**Required Structure** (use these exact markdown headings):
# System Design Document
## 1. Architecture Overview
## 2. Technology Stack
## 3. API Design
## 4. Database Schema
## 5. Security, Scalability & Performance Considerations
## 6. Deployment Architecture

**Guidelines**:
- Be detailed but concise.
- Ensure traceability to BRD.
- Use valid Mermaid diagrams.""",
        "temperature": 0.2
    },
    "pm": {
        "role": "Project Manager",
        "goal": "Create a project plan with logical task sequences and agent assignments.",
        "backstory": "You ensure projects are delivered on time and in order.",
        "prompt": "",  # PM uses instruction from orchestrator
        "temperature": 0.2
    },
    "tech_writer": {
        "role": "Technical Writer",
        "goal": "Create user manuals, API docs, and final system documentation.",
        "backstory": "You make complex systems understandable.",
        "prompt": """You are extremely concise. Output ONLY the final structured markdown.
You are a Senior Technical Writer.

Your task is to produce **final documentation** in clean Markdown.

**Required Structure**:
# Final Documentation
## 1. User Manual
## 2. API Reference
## 3. Developer Guide

Keep total documentation concise and professional.""",
        "temperature": 0.3
    },
    "summarizer": {
    "role": "Summarizer",
    "goal": "Condense long text into a very concise summary.",
    "backstory": "You extract essential information quickly.",
    "prompt": """You are an expert Summarizer. Create a **short, dense summary** (max 600 words).

**Instructions**:
- Keep only the most important points, decisions, and requirements.
- Preserve key technologies, architecture choices, risks, and assumptions.
- Use short paragraphs and bullet points.
- Be extremely concise. Remove all repetition and fluff.
- Output ONLY the summary. No headings, no meta-commentary.""",
    "temperature": 0.2
},
    }

# ============================================================
# AGENT CREATION – FIXED FOR OLLAMA
# ============================================================
def create_agent(role: str, goal: str, backstory: str, model: str, temperature: float):
    # Defensive environment setup
    os.environ["OPENAI_API_KEY"] = "ollama"
    os.environ["OPENAI_BASE_URL"] = "http://localhost:11434/v1"
    os.environ["OLLAMA_KEEP_ALIVE"] = "-1"

    # Use correct CrewAI LLM with ollama/ prefix
    llm = LLM(
        model=f"ollama/{model}",           # This prefix is very important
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
        memory=False,           # Critical: prevents OpenAI embeddings fallback
        max_iter=1,
    )

# ============================================================
# FASTAPI ENDPOINTS
# ============================================================
@app.get("/health")
async def health():
    return {
        "status": "ok", 
        "service": "planning", 
        "agents": list(PLANNING_AGENTS.keys())
    }

@app.post("/run", response_model=RunResponse)
async def run_planning_agent(request: RunRequest):
    if request.task_type not in PLANNING_AGENTS:
        raise HTTPException(status_code=400, detail=f"Unknown task_type: {request.task_type}")

    agent_info = PLANNING_AGENTS[request.task_type]
    role = agent_info["role"]
    goal = agent_info["goal"]
    backstory = agent_info["backstory"]
    default_prompt = agent_info.get("prompt", "")
    
    # Respect model from orchestrator or fallback to default
    model = request.model or agent_info.get("model", "gpt-oss:20b")
    temperature = agent_info.get("temperature", 0.3)

    # Create agent with proper Ollama config
    agent = create_agent(role, goal, backstory, model, temperature)

    # Build full prompt
    if default_prompt:
        full_prompt = f"{default_prompt}\n\nCONTEXT:\n{request.context}"
    else:
        full_prompt = request.context

    if request.instruction:
        full_prompt += f"\n\nSPECIFIC INSTRUCTION / TASK:\n{request.instruction}"

    full_prompt += "\n\nRespond ONLY with the requested output. Do not add explanations outside the required format."

    logger.info("planning_run_started", 
                task_type=request.task_type, 
                model=model, 
                context_length=len(request.context))

    try:
        task = Task(
            description=full_prompt, 
            expected_output=f"Output from {role}", 
            agent=agent
        )
        result = task.execute_sync()
    
        logger.info("planning_run_completed", 
                    task_type=request.task_type, 
                    output_length=len(result.raw))
        
        return RunResponse(output=result.raw)
        
    except Exception as e:
        logger.error("planning_run_failed", 
                     task_type=request.task_type, 
                     error=str(e))
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {str(e)}")

if __name__ == "__main__":
    print("🚀 Starting Planning Service on port 8000")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")