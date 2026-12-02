# 2IC80 Lab on Offensive Computer Security

SupportHub is a demo workspace for support tickets, projects, documents, team messaging, and finance approvals. This repository contains the midterm code deliverable for [TU/e course 2IC80](https://canvas.tue.nl/courses/34450).

- [source/](source/) contains the SupportHub application and the Pi's Docker Compose configuration.
- [scripts/](scripts/) is where the group will add its vulnerability demonstration scripts.

## Run SupportHub locally

The Compose file binds port 3001 to the Pi's Tailscale address. To run SupportHub on your own machine, use Docker from the repository root:

```sh
docker build -t supporthub-local ./source
docker run --rm -p 127.0.0.1:3001:8080 --mount source=supporthub-local-data,target=/data supporthub-local
```

Open [SupportHub](http://127.0.0.1:3001/) in your browser. The sign-in page provides demo credentials, and the app seeds a SQLite database with fictional data on first startup.
