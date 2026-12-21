# Keep authorization outside Hermes

Hermes owns worker scheduling and task handoffs, but a completed task is neither evidence of success nor permission to publish. NousSweeper keeps revision-bound evidence and grants independently and rechecks both before mutation. This adds reconciliation work but prevents workers, including those maintaining NousSweeper itself, from authorizing their own changes.
