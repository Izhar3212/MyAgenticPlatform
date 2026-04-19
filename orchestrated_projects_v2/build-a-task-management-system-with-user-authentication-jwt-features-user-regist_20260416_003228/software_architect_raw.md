# System Design Document (SDD) - Task Management System with User Authentication

## 1. Introduction
This SDD describes the detailed design of the task management system that utilizes JSON Web Token (JWT)-based user authentication. The system is designed to be efficient, secure, and intuitive, providing robust security measures while effectively managing tasks for users.

## 2. Architecture Overview
The architecture consists of three main components: User Interface (Frontend), Backend Server (Backend), and Database. They communicate with each other via RESTful APIs. The Frontend is built using React, the Backend uses FastAPI, and SQLite serves as the database for storing user data and task details.

## 3. Tech Stack
- **Frontend**: ReactJS - A JavaScript library for building user interfaces, ideal for single-page applications.
- **Backend**: FastAPI - A modern, fast (high-performance), web framework for building APIs with Python based on standard Python type hints.
- **Database**: SQLite - A C library that provides a lightweight disk-based database that doesn’t require a separate server process and allows accessing the database using a nonstandard variant of the SQL query language.
- **Infrastructure**: AWS EC2 - For deploying and running applications on a highly scalable computing cloud.

## 4. API Design
### User Management
- POST /api/users - Registers a new user with unique email IDs and password encryption (bcrypt).
- POST /api/login - Authenticates users using JWT for secure authentication.
- PUT /api/users/{user_id} - Updates user profile information including name, contact details, and avatar.

### Task Management
- GET /api/tasks - Retrieves a list of all tasks.
- POST /api/tasks - Creates a new task with a title, description, due date, assignee(s), and status (todo/in progress/completed).
- PUT /api/tasks/{task_id} - Updates an existing task's details.
- DELETE /api/tasks/{task_id} - Deletes a specific task.
- POST /api/tasks/{task_id}/complete - Marks a task as complete.
- PUT /api/tasks/{task_id}/assignees - Assigns tasks to multiple users.

## 5. Database Schema
The database schema includes two tables: `users` and `tasks`. The `users` table stores user details including unique ID, email, password (encrypted), name, contact info, and avatar. The `tasks` table maintains task information with fields such as unique ID, title, description, due date, assignee(s), status, etc.

## 6. Security Considerations
- JWT is used for secure user authentication and data transmission over HTTPS protocol. This ensures that the tokens are encrypted and cannot be intercepted without the secret key.
- Passwords are stored in an encrypted format using bcrypt for enhanced security.
- All API calls should be made over HTTPS to ensure secure communication.
- Regular security audits, updates, and vulnerability assessments are conducted to keep the system secure.

## 7. Deployment Architecture
The application will be deployed on AWS EC2 instances. The Frontend React app will be served via an Nginx server, while FastAPI backend server runs as a separate service. SQLite database is hosted locally or remotely depending upon requirements. Regular backups are performed to ensure data safety and availability.

```mermaid
graph TD;
    A[Frontend] --> B{Backend};
    C[Database] --> B;
    B --> A;
    D[AWS EC2 Instances] --> B;
```

# Conclusion
This SDD provides a detailed design for the task management system with JWT-based user authentication. It outlines the architecture, tech stack, API design, database schema, security considerations, and deployment plan of the system. The combination of FastAPI, SQLite, ReactJS on AWS EC2 ensures efficient performance, secure data handling, and intuitive user experience while providing robust security measures.
