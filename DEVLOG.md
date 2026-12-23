# \## 23 December 2026 – V7.2

# 

# \### Features

# \- Login-first authentication and guided onboarding

# \- Evaluation dashboard and adversarial safety checks

# \- Improved Groq tool calling and conversational follow-ups

# 

# \### Issue encountered

# Groq returned HTTP 400 during a follow-up question.

# The initial live verification passed only 1 of 5 checks.

# 

# \### Resolution

# Applied an AI-assisted patch clarifying tool argument instructions,

# improving fallback handling and adding regression tests.

# 

# \### Verification

# \- 113 automated tests passed

# \- 30/30 guardrail checks passed

# \- 5/5 live Groq checks passed

# \- 35/40 sample evaluations passed

# \- 0 detected constraint violations

# \- Database restart persistence passed

# 

# \### AI assistance

# ChatGPT and Codex assisted with implementation, debugging,

# test generation and documentation. I installed the changes

# and ran the verification commands locally.

