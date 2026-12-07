# SupportHub · 2IC80 Lab on Offensive Computer Security

SupportHub is a demo workspace for support tickets, projects, documents, team messaging, and finance approvals. This repository contains the midterm code deliverable for [TU/e course 2IC80](https://canvas.tue.nl/courses/34450). The app uses fictional data for the course lab.

## Run SupportHub locally

With Docker running, execute these commands from the repository root:

```sh
docker build -t supporthub-local ./source
docker run --rm -p 127.0.0.1:3001:8080 --mount source=supporthub-local-data,target=/data supporthub-local
```

Open [SupportHub](http://127.0.0.1:3001/) and sign in with the demo credentials shown on the page. On first startup, SupportHub seeds a SQLite database with fictional data. The named Docker volume keeps your changes between runs.

The [Compose configuration](source/compose.yaml) is for the Raspberry Pi deployment and binds to the Pi's Tailscale address. Use the commands above for a local run.

## Try the demo

1. Open **Overview** after signing in to see the workspace summary and recent tickets.
2. Select **New ticket**, enter a subject and description, and submit it. Open **Support tickets** to find the new entry.
3. Browse **Projects & tasks**, **Team messages**, **Documents**, or **Finance** to explore the seeded workspace.

## Repository layout

| Path | Contents |
| --- | --- |
| [`source/app.py`](source/app.py) | Python HTTP server, API routes, and SQLite setup and seed data |
| [`source/static/index.html`](source/static/index.html) | Browser interface, styles, and client-side JavaScript |
| [`source/Dockerfile`](source/Dockerfile) | Container image for SupportHub |
| [`source/compose.yaml`](source/compose.yaml) | Docker Compose configuration for the Raspberry Pi |
| `scripts/` | Course lab demonstration script |
