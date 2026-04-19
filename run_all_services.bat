@echo off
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
