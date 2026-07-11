# Development Rules

## Project Hope Engineering Rules

---

# 1. General Rule

All development work must follow the principle:

> Build simple, understand deeply, improve continuously.

---

Project Hope is an early-stage product.

The priority is:

1. Validate user value.
2. Build reliable core experience.
3. Keep architecture understandable.
4. Prepare for future expansion.

---

# 2. Documentation First

Before implementing a major feature:

Claude Code must check:

```text
docs/foundation/

docs/product/

docs/architecture/

docs/prompts/

docs/claude_code/
```

---

If implementation conflicts with documentation:

Stop and explain the conflict.

Do not silently change product direction.

---

# 3. Project Structure Rules

Keep the project organized.

Recommended structure:

```text
Life Operating System/

├── docs/

├── frontend/

├── backend/

├── database/

├── prompts/

├── tests/

└── README.md
```

---

Do not place temporary files in the main project directory.

---

# 4. Technology Selection Rules

Before adding a new technology:

Explain:

* Why it is needed.
* What problem it solves.
* Alternatives considered.
* Cost impact.

---

Prefer:

* Open source.
* Free tiers.
* Mature technologies.
* Simple deployment.

---

Avoid:

* Complex distributed systems.
* Unnecessary microservices.
* Expensive infrastructure.

---

# 5. Code Modification Rules

Before modifying existing code:

Understand:

* Current structure.
* Existing dependencies.
* Possible impact.

---

Avoid:

* Large uncontrolled rewrites.
* Deleting working features.
* Changing unrelated modules.

---

Prefer:

Small incremental changes.

---

# 6. Dependency Management

Every dependency should have a reason.

Before adding packages:

Check:

* Is it necessary?
* Is there a simpler solution?
* Will it increase maintenance difficulty?

---

Remove unused dependencies.

---

# 7. Environment Management

Development environment must be documented.

Record:

* Required software versions.
* Installation steps.
* Environment variables.
* Configuration methods.

---

Never rely on undocumented local settings.

---

# 8. API Development Rules

APIs should be:

* Clear.
* Consistent.
* Documented.

---

Every API should define:

* Purpose.
* Request format.
* Response format.
* Error handling.

---

Avoid creating unnecessary endpoints.

---

# 9. Database Rules

Database design must follow:

User data belongs to the user.

---

Important rules:

* Respect privacy.
* Avoid unnecessary data collection.
* Support deletion.
* Keep schemas understandable.

---

Memory-related data requires user consent.

---

# 10. AI Prompt Rules

AI behavior must be controlled through documented prompts.

Prompt changes should:

* Be versioned.
* Have explanations.
* Be tested.

---

Do not directly hard-code important AI personality logic into random code files.

---

# 11. Testing Rules

Before declaring a feature complete:

Perform:

## Functional Test

Does it work?

---

## User Experience Test

Does it match the intended experience?

---

## Failure Test

What happens when something goes wrong?

---

# 12. Git Rules

Use meaningful commits.

Example:

Good:

```text
Add conversation API endpoint
```

Bad:

```text
update
```

---

Commit should represent:

One clear change.

---

# 13. Security Rules

Never expose:

* API keys.
* Passwords.
* Private configuration.

---

Use:

Environment variables.

---

Example:

```text
.env
```

should not be committed.

---

# 14. AI Cost Control

Because Project Hope has limited budget:

Monitor:

* API usage.
* Token consumption.
* Model selection.

---

Prefer:

Using smaller models where quality is sufficient.

---

# 15. Founder Learning Rule

The system should not become impossible for the founder to understand.

---

When introducing complex concepts:

Explain:

* What it does.
* Why it exists.
* Whether it is necessary now.

---

# 16. Final Engineering Rule

The best architecture is not the most complicated one.

The best architecture is:

> The simplest system that can create meaningful value for users.

---

End of Development Rules.
