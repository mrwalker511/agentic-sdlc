# agentic-sdlc

An agentic software development lifecycle system that routes work between local models (llama.cpp) and frontier models (Vertex AI).

Local models read, draft and run checks. Frontier models plan, take the hard coding and review. Every result is verified by tests before it moves on.

Status: early. The first milestone takes one task file to a draft pull request, local first, escalating to a frontier model when tests fail.
