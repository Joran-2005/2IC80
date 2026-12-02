# 2IC80 Lab on Offensive Computer Security

SupportHub is a demo workspace for support tickets, projects, documents, team messaging, and finance approvals. This repository contains the midterm code deliverable for [TU/e course 2IC80](https://canvas.tue.nl/courses/34450).

- [source/](source/) contains the SupportHub application and Docker setup.
- [scripts/](scripts/) is where the group will add its vulnerability demonstration scripts.

## Run SupportHub locally

With Docker and Docker Compose installed, run from the repository root:

```sh
cd source
docker compose up --build
```

Open [SupportHub](http://127.0.0.1:3001/) in your browser. The sign-in page provides demo credentials, and the app seeds a SQLite database with fictional data on first startup.
